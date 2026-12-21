"""
Freeform Canvas Scene (Infinite SceneRect, Dotted & Ruled Paper Backgrounds, Freehand Drawing, Shape Snapping & Serialization)
"""

import math
import time
from PyQt6.QtWidgets import QGraphicsScene, QGraphicsPathItem, QGraphicsProxyWidget
from PyQt6.QtGui import QPen, QColor, QBrush, QPainterPath, QPainter
from PyQt6.QtCore import Qt, QRectF, QPointF, QTimer, QThread, pyqtSignal

from .theme_manager import ThemeManager
from .items.ink_stroke import InkStroke
from .items.sticky_note import StickyNote
from .items.handwriting_note import HandwritingNote
from .items.table_item import TableItem
from .items.card_item import CardItem
from .items.graph_card import GraphCard
from .items.video_float_item import VideoFloatItem
from .items.answer_bubble import AnswerBubble
from .items.group_selection import GroupSelection
from .items.image_item import ImageItem
from .items.smart_shape_item import SmartShapeItem
from .items.remote_cursor import RemoteCollaboratorCursor
from .shape_handles import ShapeResizeHandles
from .shape_properties_panel import ShapePropertiesPanel
from .stroke_processor import (
    StrokeProcessor, HOLD_DURATION_MS, HOLD_MOVE_THRESHOLD_PX, SHAPE_DEBUG
)
from .penecho_integration import (
    PenechoDrawItem, PenechoAnimationItem, PenechoMixedTextItem,
    PenechoSummonItem, PenechoLassoOverlay, PenechoDraftLayerItem, point_in_polygon
)

class CanvasScene(QGraphicsScene):
    ink_written_detected = pyqtSignal(str, QPointF)
    recognition_requested = pyqtSignal(object, QPointF) # Emits RecognitionRequest
    auto_ai_failed = pyqtSignal(str)
    # Emitted whenever the scene content changes (stroke, erase, shape add/remove).
    # MainWindow connects this to the debounced autosave timer.
    scene_changed = pyqtSignal()

    # Collaboration signals (outbound to CollabSessionManager)
    item_collaborated_add = pyqtSignal(dict)
    item_collaborated_update = pyqtSignal(dict)
    item_collaborated_delete = pyqtSignal(list)
    cursor_collaborated_move = pyqtSignal(float, float)
    canvas_collaborated_clear = pyqtSignal()
    bg_collaborated_changed = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        # Infinite canvas bounds
        self.setSceneRect(QRectF(-50000, -50000, 100000, 100000))
        
        # Background mode: "dotted", "ruled", or "blank"
        self.background_mode = "blank"
        
        # Active tool state: "select", "pen", "highlighter", "eraser"
        self.active_tool = "select"
        self.pen_color = "#1c1c1e"
        self.pen_width = 3.0
        self.highlighter_color = "#ffe066"
        self.active_shape_type = "rectangle"
        self.eraser_size = 2 # 1=small, 2=medium, 3=large
        
        self.stroke_processor = StrokeProcessor(enable_smart_shapes=True, enable_smoothing=True)
        from app.services.recognition.stroke_grouper import StrokeGrouper
        self.stroke_grouper = StrokeGrouper()
        
        self._current_path_item = None
        self._current_painter_path = None
        self._stroke_start_pos = None
        self._is_erasing = False

        # Live Hold-to-Snap State Machine
        self._hold_snap_timer = QTimer(self)
        self._hold_snap_timer.setSingleShot(True)
        self._hold_snap_timer.timeout.connect(self._on_hold_snap_timeout)
        self._hold_last_pos = None

        tm = ThemeManager.instance()
        if tm.is_dark():
            self.pen_color = "#ffffff"
        tm.theme_changed.connect(self._on_theme_changed)
        self._is_live_snapped = False
        self._snapped_shape_item = None

        # Active Shape & Overlay Controls
        self._active_shape_item: SmartShapeItem = None
        self._active_handles: ShapeResizeHandles = None
        self._active_properties_panel: ShapePropertiesPanel = None

        # Auto-convert handwriting timer (Apple Notes Math Notes style)
        self._recent_ink_strokes = []
        self._auto_convert_timer = QTimer(self)
        self._auto_convert_timer.setSingleShot(True)
        self._auto_convert_timer.timeout.connect(self._on_auto_convert_ink)

        # Freehand Lasso Tool State
        self._lasso_path_item = None
        self._lasso_points = []

        # PenEcho Auto-AI Engine (Post-stroke attention detection)
        # Disabled by default — only the explicit "Ask AI" button (or the user opting
        # into Auto-AI mode via the Magic Orb menu) should trigger a solve request.
        self.auto_ai_enabled = False
        self.auto_ai_delay_sec = 2.0
        self._auto_ai_timer = QTimer(self)
        self._auto_ai_timer.setSingleShot(True)
        self._auto_ai_timer.timeout.connect(self._on_auto_ai_timeout)
        self._ocr_in_flight = False

        # Collaboration state
        self._is_remote_event = False
        self._remote_cursors: dict = {}
        self._last_cursor_emit_time = 0.0
        self._item_pos_before_drag: dict = {}
        self.notebook_id = None

        import uuid
        self._stable_board_id = str(uuid.uuid4())
        self.revision = 1
        self.scene_changed.connect(self._increment_revision)

    def _increment_revision(self):
        self.revision += 1

    def get_revision(self) -> int:
        return self.revision

    def get_active_board_id(self) -> str:
        return self.notebook_id or self._stable_board_id

    def set_notebook_id(self, notebook_id: str):
        self.notebook_id = notebook_id

    def reset_context(self, notebook_id=None, clear_items: bool = False):
        """Reset transient ink/OCR grouping when switching notebook/subject context."""
        self._auto_ai_timer.stop()
        self._auto_convert_timer.stop()
        self._ocr_in_flight = False
        self._recent_ink_strokes.clear()
        from app.services.recognition.stroke_grouper import StrokeGrouper
        self.stroke_grouper = StrokeGrouper()
        self.notebook_id = notebook_id
        if clear_items:
            was_remote = self._is_remote_event
            self._is_remote_event = True  # do not broadcast a destructive collaboration clear on navigation
            try:
                self.deactivate_active_shape()
                self.clear()
                self.clear_remote_cursors()
            finally:
                self._is_remote_event = was_remote

    def _on_theme_changed(self, theme_name: str):
        is_dark = theme_name == "dark"
        
        # 1. Update default pen color to maintain high contrast readability
        if is_dark and self.pen_color in ["#1c1c1e", "#000000", "#0b2545", "#0f172a", "#111111"]:
            self.pen_color = "#ffffff"
        elif not is_dark and self.pen_color in ["#ffffff", "#f4f4f5", "#f8f9fa", "#e2e8f0"]:
            self.pen_color = "#1c1c1e"

        # 2. Automatically adjust existing canvas stroke & item colors for maximum legibility!
        for item in self.items():
            if isinstance(item, InkStroke):
                col = item.pen().color().name().lower()
                if is_dark and col in ["#1c1c1e", "#000000", "#0b2545", "#0f172a", "#111111"]:
                    new_pen = QPen(QColor("#ffffff"), item.stroke_width)
                    new_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                    new_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                    item.setPen(new_pen)
                    item.stroke_color = QColor("#ffffff")
                elif not is_dark and col in ["#ffffff", "#f4f4f5", "#f8f9fa", "#e2e8f0"]:
                    new_pen = QPen(QColor("#1c1c1e"), item.stroke_width)
                    new_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                    new_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                    item.setPen(new_pen)
                    item.stroke_color = QColor("#1c1c1e")
            elif isinstance(item, SmartShapeItem):
                col = item.pen.color().name().lower()
                if is_dark and col in ["#1c1c1e", "#000000", "#0b2545", "#0f172a", "#111111"]:
                    item.set_pen_color("#ffffff")
                elif not is_dark and col in ["#ffffff", "#f4f4f5", "#f8f9fa", "#e2e8f0"]:
                    item.set_pen_color("#1c1c1e")
                    
        self.update()

    def set_highlighter_color(self, color_hex: str):
        self.highlighter_color = color_hex
        self.active_tool = "highlighter"

    def set_pen_color(self, color_hex: str):
        self.pen_color = color_hex
        self.active_tool = "pen"

    def set_background_mode(self, mode: str):
        if mode in ["dotted", "ruled", "blank", "math_ruled"]:
            self.background_mode = mode
            self.update()
            if not self._is_remote_event:
                self.bg_collaborated_changed.emit(mode)

    def drawBackground(self, painter: QPainter, rect: QRectF):
        c = ThemeManager.instance().get_colors()

        if self.background_mode == "blank":
            painter.fillRect(rect, QColor(c["canvas_bg"]))
            return
        painter.fillRect(rect, QColor(c["canvas_bg"]))
              
        grid_size = 28
        left = int(rect.left()) - (int(rect.left()) % grid_size)
        top = int(rect.top()) - (int(rect.top()) % grid_size)
        right = int(rect.right())
        bottom = int(rect.bottom())

        grid_pen_color = QColor(c["canvas_grid"])

        if self.background_mode == "dotted":
            painter.setPen(QPen(grid_pen_color, 1.5))
            for x in range(left, right, grid_size):
                for y in range(top, bottom, grid_size):
                    painter.drawPoint(x, y)
                    
        elif self.background_mode == "ruled":
            painter.setPen(QPen(grid_pen_color, 1))
            for y in range(top, bottom, grid_size):
                painter.drawLine(left, y, right, y)

        elif self.background_mode == "math_ruled":
            painter.setPen(QPen(grid_pen_color, 1))
            for y in range(top, bottom, grid_size):
                painter.drawLine(left, y, right, y)
            for x in range(left, right, grid_size):
                painter.drawLine(x, top, x, bottom)

    def erase_items_at(self, pos: QPointF):
        radius = self.eraser_size * 5  # 1=5px, 2=10px, 3=15px
        path = QPainterPath()
        path.addEllipse(pos, radius, radius)
        
        items = self.items(path, Qt.ItemSelectionMode.IntersectsItemShape)
        erased_any = False
        erased_ids = []
        for item in items:
            if item.scene() == self:
                if item == self._active_handles or item == self._active_properties_panel:
                    continue
                if isinstance(item, RemoteCollaboratorCursor):
                    continue
                if item == self._active_shape_item:
                    self.deactivate_active_shape()
                iid = getattr(item, "item_id", None)
                if iid:
                    erased_ids.append(iid)
                self.removeItem(item)
                erased_any = True
        if erased_any:
            self.scene_changed.emit()
            if not self._is_remote_event and erased_ids:
                self.item_collaborated_delete.emit(erased_ids)

    def erase_selected_items(self):
        items_to_remove = list(self.selectedItems())
        erased_ids = []
        for item in items_to_remove:
            if isinstance(item, RemoteCollaboratorCursor):
                continue
            if item == self._active_shape_item:
                self.deactivate_active_shape()
            iid = getattr(item, "item_id", None)
            if iid:
                erased_ids.append(iid)
            self.removeItem(item)
        if items_to_remove:
            self.scene_changed.emit()
            if not self._is_remote_event and erased_ids:
                self.item_collaborated_delete.emit(erased_ids)

    def clear_all(self):
        self.deactivate_active_shape()
        self.clear()
        self.clear_remote_cursors()
        if not self._is_remote_event:
            self.canvas_collaborated_clear.emit()

    def activate_shape(self, shape_item):
        """Activates an item, attaching interactive resize handles and properties panel."""
        if not shape_item or shape_item.scene() != self:
            return

        if self._active_shape_item == shape_item:
            return

        self.deactivate_active_shape()

        self._active_shape_item = shape_item
        
        if isinstance(shape_item, SmartShapeItem):
            self._active_handles = ShapeResizeHandles(shape_item)
            self._active_properties_panel = ShapePropertiesPanel(shape_item)
            self._active_handles.signals.geometry_changed.connect(self._active_properties_panel.refresh)
        else:
            from .bounding_box_handles import BoundingBoxHandles
            self._active_handles = BoundingBoxHandles(shape_item)
            self._active_properties_panel = None

    def deactivate_active_shape(self):
        """Deactivates active shape and hides handles and properties toolbar.
        Also clears Qt's native selection state so selectedItems() stays in sync
        with the visual deselection — preventing the Delete handler from acting on
        a shape that the user has already visually dismissed.
        """
        if self._active_handles:
            self._active_handles.setParentItem(None)
            if self._active_handles.scene() == self:
                self.removeItem(self._active_handles)
            self._active_handles = None

        if self._active_properties_panel:
            self._active_properties_panel.detach_from_scene()
            if self._active_properties_panel.scene() == self:
                self.removeItem(self._active_properties_panel)
            self._active_properties_panel = None

        # Always clear Qt selection state so Delete/Backspace key handler (which
        # reads scene.selectedItems()) cannot delete a shape that is no longer
        # visually active.  clearSelection() is safe to call even when nothing
        # is selected.
        self.clearSelection()

        self._active_shape_item = None

    def _on_hold_snap_timeout(self):
        """Fires only when user holds cursor steady for HOLD_DURATION_MS after drawing.
        Delegates classification and snapping entirely to StrokeProcessor.classify_and_snap.
        Shape snapping must NEVER happen on release — only here.
        """
        if SHAPE_DEBUG:
            pt_count = len(self.stroke_processor.raw_points) if self.stroke_processor else 0
            print(f"[HoldSnapTimer] TIMEOUT FIRED! Evaluating stroke with {pt_count} points...", flush=True)

        if not self._current_path_item or not self.stroke_processor.raw_points:
            if SHAPE_DEBUG:
                print(f"[HoldSnapTimer] Timeout aborted: missing path_item or raw_points", flush=True)
            return

        tool_name = self.active_tool
        color = self.highlighter_color if tool_name == "highlighter" else self.pen_color

        snapped_item = self.stroke_processor.classify_and_snap(
            color=color,
            width=self.pen_width,
            tool_mode=tool_name
        )

        if isinstance(snapped_item, SmartShapeItem):
            if SHAPE_DEBUG:
                print(f"[HoldSnapTimer] SNAP SUCCESS! Replacing raw stroke with SmartShapeItem({snapped_item.stroke_type}) live while held.", flush=True)
            # Hide live raw path and show snapped shape
            if self._current_path_item and self._current_path_item.scene() == self:
                old_id = getattr(self._current_path_item, "item_id", None)
                self.removeItem(self._current_path_item)
                if not self._is_remote_event and old_id:
                    self.item_collaborated_delete.emit([old_id])

            self.addItem(snapped_item)
            self._snapped_shape_item = snapped_item
            self._is_live_snapped = True
            self.activate_shape(snapped_item)
            self.scene_changed.emit()
            if not self._is_remote_event and hasattr(snapped_item, "to_dict"):
                self.item_collaborated_add.emit(snapped_item.to_dict())
        else:
            if SHAPE_DEBUG:
                print(f"[HoldSnapTimer] Classified as handwriting. Kept raw stroke.", flush=True)

    def to_dict_list(self) -> list[dict]:
        items_data = [{"type": "_canvas_meta", "background_mode": self.background_mode}]
        for item in self.items():
            if hasattr(item, "to_dict") and item not in [self._active_handles, self._active_properties_panel] and not isinstance(item, (PenechoLassoOverlay, PenechoDraftLayerItem, RemoteCollaboratorCursor)):
                try:
                    items_data.append(item.to_dict())
                except Exception as err:
                    print(f"[CanvasScene] Notice serializing item: {err}")
        return items_data

    # ── Collaboration Remote Application Handlers ─────────────────────────────

    def find_item_by_id(self, item_id: str):
        """Looks up an item in the scene matching item_id."""
        if not item_id:
            return None
        for item in self.items():
            if getattr(item, "item_id", None) == item_id:
                return item
        return None

    def apply_remote_sync(self, board_data: dict):
        """Replaces entire canvas state with remote full-sync snapshot."""
        self._is_remote_event = True
        try:
            items_list = board_data.get("items", [])
            bg_mode = board_data.get("background_mode", "blank")
            self.load_from_dict_list(items_list)
            self.set_background_mode(bg_mode)
        finally:
            self._is_remote_event = False

    def apply_remote_item_add(self, item_dict: dict):
        """Adds a remote item (stroke, note, shape) to the canvas."""
        item_id = item_dict.get("item_id")
        if item_id and self.find_item_by_id(item_id):
            self.apply_remote_item_update(item_dict)
            return

        self._is_remote_event = True
        try:
            item = self.create_item_from_dict(item_dict)
            if item:
                x = item_dict.get("x", 0)
                y = item_dict.get("y", 0)
                item.setPos(x, y)
                if "z_value" in item_dict:
                    item.setZValue(item_dict["z_value"])
                if item_id:
                    item.item_id = item_id
                self.addItem(item)
                self.scene_changed.emit()
        finally:
            self._is_remote_event = False

    def apply_remote_item_update(self, item_dict: dict):
        """Updates geometry, position, or content of a remote item."""
        item_id = item_dict.get("item_id")
        item = self.find_item_by_id(item_id)
        if not item:
            self.apply_remote_item_add(item_dict)
            return

        self._is_remote_event = True
        try:
            x = item_dict.get("x")
            y = item_dict.get("y")
            if x is not None and y is not None:
                item.setPos(x, y)
            
            itype = item_dict.get("type")
            if itype == "StickyNote" and hasattr(item, "widget"):
                new_text = item_dict.get("text", "")
                if hasattr(item.widget, "text_edit") and item.widget.text_edit.toPlainText() != new_text:
                    item.widget.text_edit.setPlainText(new_text)
            elif itype == "HandwritingNote" and hasattr(item, "widget"):
                new_text = item_dict.get("text", "")
                if hasattr(item.widget, "text_edit") and item.widget.text_edit.toPlainText() != new_text:
                    item.widget.text_edit.setPlainText(new_text)
            elif itype == "SmartShapeItem":
                dims = item_dict.get("dimensions_px")
                if dims and hasattr(item, "set_dimensions_px"):
                    item.set_dimensions_px(dims)
            elif itype == "InteractiveCanvasWidget" and hasattr(item, "container"):
                if "is_minimized" in item_dict and item.container.is_minimized != item_dict["is_minimized"]:
                    item.container._toggle_minimize()
            self.update()
            self.scene_changed.emit()
        finally:
            self._is_remote_event = False

    def apply_remote_item_delete(self, item_ids: list):
        """Removes items deleted by a collaborator."""
        self._is_remote_event = True
        try:
            for item_id in item_ids:
                item = self.find_item_by_id(item_id)
                if item and item.scene() == self:
                    if item == self._active_shape_item:
                        self.deactivate_active_shape()
                    self.removeItem(item)
            self.scene_changed.emit()
        finally:
            self._is_remote_event = False

    def apply_remote_clear(self):
        """Clears board when collaborator clears all."""
        self._is_remote_event = True
        try:
            self.clear_all()
            self.scene_changed.emit()
        finally:
            self._is_remote_event = False

    def apply_remote_bg(self, mode: str):
        self._is_remote_event = True
        try:
            self.set_background_mode(mode)
        finally:
            self._is_remote_event = False

    def apply_remote_cursor(self, client_id: str, name: str, color: str, x: float, y: float):
        """Updates remote collaborator cursor position and badge."""
        cursor = self._remote_cursors.get(client_id)
        if not cursor or cursor.scene() != self:
            cursor = RemoteCollaboratorCursor(client_id, name, color)
            self.addItem(cursor)
            self._remote_cursors[client_id] = cursor
        cursor.update_info(name, color)
        cursor.set_position(x, y)

    def remove_remote_cursor(self, client_id: str):
        if client_id in self._remote_cursors:
            cursor = self._remote_cursors.pop(client_id)
            self.removeItem(cursor)

    def remove_strokes_by_id(self, stroke_ids: list[str]):
        """Remove specific strokes from the scene, usually after successful transactional replacement."""
        if not stroke_ids:
            return
            
        target_ids = set(stroke_ids)
        for item in list(self.items()):
            if isinstance(item, InkStroke) and hasattr(item, "item_id") and item.item_id in target_ids:
                self.removeItem(item)
                if item in self._recent_ink_strokes:
                    self._recent_ink_strokes.remove(item)

    def clear_remote_cursors(self):
        for cursor in list(self._remote_cursors.values()):
            if cursor.scene() == self:
                self.removeItem(cursor)
        self._remote_cursors.clear()

    def load_from_dict_list(self, items_data: list[dict], video_requested_callback=None, solve_requested_callback=None):
        self.clear_all()
        if not items_data:
            return

        for data in items_data:
            itype = data.get("type")
            if itype == "_canvas_meta":
                bg_mode = data.get("background_mode", "ruled")
                self.set_background_mode(bg_mode)
                continue

            x = data.get("x", 0)
            y = data.get("y", 0)

            item = self.create_item_from_dict(data)
            if item:
                item.setPos(x, y)
                if "z_value" in data:
                    item.setZValue(data["z_value"])
                if "item_id" in data and data["item_id"]:
                    item.item_id = data["item_id"]
                self.addItem(item)

    def create_item_from_dict(self, data: dict):
        """Deserializes a single item dict into a QGraphicsItem subclass.
        Returns None for unknown types and logs a warning — never silently drops data.
        """
        itype = data.get("type")
        item = None

        if itype == "SmartShapeItem":
            pen = QPen(QColor(data.get("color", "#1c1c1e")), data.get("width", 3.0))
            item = SmartShapeItem(
                shape_type=data.get("stroke_type", "rectangle"),
                fit_data={},
                pen=pen,
                raw_stroke=data.get("raw_stroke", [])
            )
            dims = data.get("dimensions_px", {})
            if dims:
                item.set_dimensions_px(dims)

        elif itype == "InkStroke":
            # NOTE: to_dict() saves key "elements" — NOT "path_elements".
            path = QPainterPath()
            elements = data.get("elements") or data.get("path_elements", [])
            i = 0
            while i < len(elements):
                el = elements[i]
                el_type = el.get("type", -1)
                if el_type == 0:   # MoveTo
                    path.moveTo(el["x"], el["y"])
                    i += 1
                elif el_type == 1: # LineTo
                    path.lineTo(el["x"], el["y"])
                    i += 1
                elif el_type == 2: # CurveTo (control point 1 — next two are ctrl2 + end)
                    if i + 2 < len(elements):
                        el2, el3 = elements[i + 1], elements[i + 2]
                        path.cubicTo(el["x"], el["y"], el2["x"], el2["y"], el3["x"], el3["y"])
                        i += 3
                    else:
                        i += 1  # Incomplete curve — skip
                else:
                    i += 1  # CurveToData or unknown — already consumed by type 2
            item = InkStroke(
                path=path,
                tool_mode=data.get("tool_mode", "pen"),
                color=data.get("color", "#1c1c1e"),
                width=data.get("width", 3.0)
            )
            
            if "raw_points" in data:
                item.raw_stroke = data["raw_points"]
            if "processed_points" in data:
                item.processed_stroke = data["processed_points"]
            if "classification" in data:
                item.stroke_type = data["classification"]
            if "classification_confidence" in data:
                item.classification_confidence = data["classification_confidence"]

        elif itype == "TextBoxItem":
            from .items.text_box_item import TextBoxItem
            item = TextBoxItem(text=data.get("text", ""))

        elif itype == "ImageItem":
            import base64
            from PyQt6.QtGui import QImage, QPixmap
            # to_dict() saves key "image_b64" — support both for backward compat.
            b64_data = data.get("image_b64") or data.get("image_base64", "")
            if b64_data:
                try:
                    img_data = base64.b64decode(b64_data)
                    img = QImage.fromData(img_data)
                    if not img.isNull():
                        item = ImageItem(QPixmap.fromImage(img))
                        saved_scale = data.get("scale")
                        if saved_scale is not None:
                            item.setScale(saved_scale)
                except Exception as err:
                    print(f"[CanvasScene] Warning: Could not decode ImageItem: {err}")

        elif itype == "StickyNote":
            item = StickyNote(text=data.get("text", ""), color_key=data.get("color_key", "yellow"))
            # Restore minimized state
            if data.get("is_minimized") and hasattr(item, 'widget'):
                item.widget._toggle_minimize()

        elif itype == "HandwritingNote":
            item = HandwritingNote(text=data.get("text", ""))
            # Restore minimized and font state
            if hasattr(item, 'widget'):
                if data.get("is_minimized"):
                    item.widget._toggle_minimize()
                if "use_handwriting_font" in data:
                    item.widget.use_handwriting_font = data["use_handwriting_font"]

        elif itype == "TableItem":
            item = TableItem(headers=data.get("headers"), rows=data.get("rows"))

        elif itype == "CardItem":
            # to_dict() uses "subtitle" and "source_url" — NOT "content".
            item = CardItem(
                title=data.get("title", "Card"),
                subtitle=data.get("subtitle", data.get("content", "")),
                source_url=data.get("source_url", "")
            )

        elif itype == "GraphCard":
            item = GraphCard(title=data.get("title", "Plot"), image_path=data.get("image_path", ""))

        elif itype == "VideoFloatItem":
            item = VideoFloatItem(
                job_id=data.get("job_id", ""),
                title=data.get("title", "Video"),
                video_url_or_path=data.get("video_path", ""),
                media_actor=getattr(self.parent(), "current_user_id", None),
                media_context=(self.notebook_id,),
            )
            # Restore minimized state
            if data.get("is_minimized") and hasattr(item, 'player_widget'):
                item.player_widget._toggle_minimize()

        elif itype == "AnswerBubble":
            item = AnswerBubble(
                question=data.get("question", ""),
                full_text=data.get("full_text", ""),
                hints=data.get("hints", ""),
                is_direct_math=data.get("is_direct_math", False)
            )

        elif itype == "GroupSelection":
            item = GroupSelection(title=data.get("title", "Group"))
            # Restore collapsed state
            if data.get("is_collapsed") and hasattr(item, 'group_widget'):
                item.group_widget._toggle_collapse()

        elif itype == "MapPinCard":
            from .items.map_pin_card import MapPinCard
            item = MapPinCard(
                title=data.get("title", ""),
                address=data.get("address", "")
            )

        elif itype == "PenechoDrawItem":
            item = PenechoDrawItem.from_dict(data)

        elif itype == "PenechoAnimationItem":
            item = PenechoAnimationItem.from_dict(data)

        elif itype == "PenechoMixedTextItem":
            item = PenechoMixedTextItem.from_dict(data)

        elif itype == "PenechoSummonItem":
            item = PenechoSummonItem.from_dict(data)

        elif itype == "InteractiveCanvasWidget":
            from .items.interactive_widgets.dynamic_builder import (
                create_instant_widget_item, ReactionSpeedWidget, MemoryMatchWidget,
                ColorPaletteWidget, FlashcardQuizWidget, ToneSynthWidget,
                MiniSketchWidget, QuickTasksWidget, WorldClockComparisonWidget,
                ProceduralSimulationWidget, InteractiveGraphingWidget
            )
            from .items.interactive_widgets.base_interactive_widget import InteractiveCanvasItem
            from PyQt6.QtWidgets import (
                QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
                QPushButton, QLineEdit, QTextEdit, QSlider, QProgressBar,
                QCheckBox, QRadioButton, QComboBox, QSpinBox, QFrame, QScrollArea
            )
            from PyQt6.QtCore import Qt, QTimer, QPoint, QPointF, QRect, QRectF
            from PyQt6.QtGui import QFont
            import random, math, time
            from .kestrel_theme import MONO_FONT

            w_type = data.get("widget_type", "")
            title = data.get("title", "Interactive Widget")
            icon_name = data.get("icon_name", "ri.apps-line")
            state_data = data.get("state_data", {})

            # 1. Try built-in instant widget
            item = create_instant_widget_item(w_type, title=title, icon=icon_name, state_data=state_data)

            # 2. Try recreating dynamically generated widget from code
            if item is None and "widget_code" in state_data and state_data["widget_code"]:
                try:
                    scope = {
                        "__builtins__": __builtins__,
                        "QWidget": QWidget,
                        "QVBoxLayout": QVBoxLayout,
                        "QHBoxLayout": QHBoxLayout,
                        "QGridLayout": QGridLayout,
                        "QLabel": QLabel,
                        "QPushButton": QPushButton,
                        "QLineEdit": QLineEdit,
                        "QTextEdit": QTextEdit,
                        "QSlider": QSlider,
                        "QProgressBar": QProgressBar,
                        "QTimer": QTimer,
                        "QCheckBox": QCheckBox,
                        "QRadioButton": QRadioButton,
                        "QComboBox": QComboBox,
                        "QSpinBox": QSpinBox,
                        "QFrame": QFrame,
                        "QScrollArea": QScrollArea,
                        "Qt": Qt,
                        "QPoint": QPoint,
                        "QPointF": QPointF,
                        "QRect": QRect,
                        "QRectF": QRectF,
                        "QColor": QColor,
                        "QFont": QFont,
                        "QPen": QPen,
                        "QBrush": QBrush,
                        "QPainter": QPainter,
                        "QPainterPath": QPainterPath,
                        "WorldClockComparisonWidget": WorldClockComparisonWidget,
                        "ProceduralSimulationWidget": ProceduralSimulationWidget,
                        "InteractiveGraphingWidget": InteractiveGraphingWidget,
                        "ReactionSpeedWidget": ReactionSpeedWidget,
                        "MemoryMatchWidget": MemoryMatchWidget,
                        "ColorPaletteWidget": ColorPaletteWidget,
                        "FlashcardQuizWidget": FlashcardQuizWidget,
                        "ToneSynthWidget": ToneSynthWidget,
                        "MiniSketchWidget": MiniSketchWidget,
                        "QuickTasksWidget": QuickTasksWidget,
                        "random": random,
                        "math": math,
                        "time": time,
                        "MONO_FONT": MONO_FONT,
                    }
                    exec(state_data["widget_code"], scope)
                    if "GeneratedCustomWidget" in scope:
                        custom_w = scope["GeneratedCustomWidget"]()
                        item = InteractiveCanvasItem(
                            widget_type=w_type or "dynamic_custom",
                            title=title,
                            icon_name=icon_name,
                            content_widget=custom_w,
                            state_data=state_data
                        )
                except Exception as e:
                    print(f"[CanvasScene] Could not recompile custom dynamic widget: {e}")

            if item and data.get("is_minimized") and hasattr(item, "container"):
                item.container._toggle_minimize()

        else:
            print(f"[CanvasScene] WARNING: Unrecognized item type '{itype}' — skipping. "
                  f"Add a load branch in create_item_from_dict() to prevent silent data loss.")

        return item

    def handle_tablet_event(self, event, scene_pos: QPointF) -> bool:
        if self.active_tool not in ["pen", "highlighter"]:
            return False

        pressure = event.pressure() if hasattr(event, "pressure") else 1.0
        timestamp = event.timestamp() if hasattr(event, "timestamp") else time.time() * 1000.0

        event_type = event.type()
        if event_type == event.Type.TabletPress:
            self.deactivate_active_shape()
            self._stroke_start_pos = scene_pos
            self._hold_last_pos = scene_pos
            self._is_live_snapped = False
            self._snapped_shape_item = None

            self.stroke_processor.start_stroke(scene_pos, pressure=pressure, timestamp=timestamp)
            self._current_painter_path = QPainterPath()
            self._current_painter_path.moveTo(scene_pos)
            
            tool_name = self.active_tool
            color = self.highlighter_color if tool_name == "highlighter" else self.pen_color
            self._current_path_item = InkStroke(
                path=self._current_painter_path,
                tool_mode=tool_name,
                color=color,
                width=self.pen_width
            )
            self.addItem(self._current_path_item)
            self._hold_snap_timer.start(HOLD_DURATION_MS)
            return True

        elif event_type == event.Type.TabletMove and self._current_path_item:
            self.stroke_processor.add_point(scene_pos, pressure=pressure, timestamp=timestamp)
            
            # Check movement threshold for hold timer
            dist_moved = math.hypot(scene_pos.x() - self._hold_last_pos.x(), scene_pos.y() - self._hold_last_pos.y())
            if dist_moved > HOLD_MOVE_THRESHOLD_PX:
                if SHAPE_DEBUG:
                    print(f"[HoldSnapTimer] Tablet Move ({dist_moved:.2f}px > {HOLD_MOVE_THRESHOLD_PX}px) -> Resetting hold timer ({HOLD_DURATION_MS}ms)", flush=True)
                self._hold_last_pos = scene_pos
                self._hold_snap_timer.start(HOLD_DURATION_MS)
                
                # If user moved again after live snap, revert back to raw stroke
                if self._is_live_snapped:
                    if self._snapped_shape_item and self._snapped_shape_item.scene() == self:
                        self.deactivate_active_shape()
                        self.removeItem(self._snapped_shape_item)
                    self._snapped_shape_item = None
                    self._is_live_snapped = False
                    if self._current_path_item.scene() != self:
                        self.addItem(self._current_path_item)

            if not self._is_live_snapped:
                self._current_painter_path.lineTo(scene_pos)
                self._current_path_item.setPath(self._current_painter_path)
            return True

        elif event_type == event.Type.TabletRelease and self._current_path_item:
            self._hold_snap_timer.stop()
            if self._is_live_snapped and self._snapped_shape_item:
                self._current_path_item = None
                self._current_painter_path = None
                self._stroke_start_pos = None
                return True

            self.stroke_processor.add_point(scene_pos, pressure=pressure, timestamp=timestamp)
            tool_name = self.active_tool
            color = self.highlighter_color if tool_name == "highlighter" else self.pen_color
            
            # process_stroke on release always produces a handwriting item (no snapping).
            # Shape snapping only happens in _on_hold_snap_timeout.
            final_item = self.stroke_processor.process_stroke(
                color=color,
                width=self.pen_width,
                tool_mode=tool_name
            )
            
            self._finalize_ink_stroke(final_item, tool_name)

            self._current_path_item = None
            self._current_painter_path = None
            self._stroke_start_pos = None
            return True

        return False

    def _finalize_ink_stroke(self, final_item, active_tool: str):
        """Shared finalization for both mouse and tablet paths."""
        if not final_item:
            if self._current_path_item:
                self.scene_changed.emit()
                if not self._is_remote_event and hasattr(self._current_path_item, "to_dict"):
                    self.item_collaborated_add.emit(self._current_path_item.to_dict())
            return

        # 1. Clean up temporary drawing path
        if self._current_path_item and self._current_path_item.scene() == self:
            self.removeItem(self._current_path_item)
        
        # 2. Add the real stroke
        self.addItem(final_item)
        
        # 3. Add to mathematical tracking (ignore highlighters/erasers)
        if active_tool == "pen":
            import time
            import uuid
            from app.services.recognition.stroke_grouper import StrokeData
            
            if not hasattr(final_item, "item_id"):
                final_item.item_id = str(uuid.uuid4())
                
            start_ts = time.time() * 1000.0
            end_ts = time.time() * 1000.0
            if hasattr(final_item, "raw_stroke") and final_item.raw_stroke:
                first_pt = final_item.raw_stroke[0]
                last_pt = final_item.raw_stroke[-1]
                if isinstance(first_pt, dict):
                    start_ts = first_pt.get("timestamp", start_ts)
                elif isinstance(first_pt, (tuple, list)) and len(first_pt) > 3:
                    start_ts = first_pt[3]

                if isinstance(last_pt, dict):
                    end_ts = last_pt.get("timestamp", end_ts)
                elif isinstance(last_pt, (tuple, list)) and len(last_pt) > 3:
                    end_ts = last_pt[3]
                
            rect = final_item.sceneBoundingRect()
            stroke_data = StrokeData(
                stroke_id=final_item.item_id,
                x=rect.x(), y=rect.y(), w=rect.width(), h=rect.height(),
                start_ts=start_ts, end_ts=end_ts
            )
            self.stroke_grouper.add_stroke(stroke_data, board_id=self.get_active_board_id())
            
            self._recent_ink_strokes.append(final_item)
            if self.auto_ai_enabled and not getattr(self, "_ocr_in_flight", False):
                self._auto_ai_timer.start(int(getattr(self, "auto_ai_delay_sec", 2.0) * 1000))
        # 4. Emit Signals ONCE
        self.scene_changed.emit()
        if not self._is_remote_event and hasattr(final_item, "to_dict"):
            self.item_collaborated_add.emit(final_item.to_dict())

    def mousePressEvent(self, event):
        pos = event.scenePos()
        clicked_items = self.items(pos)

        # Identify clicked shape or active shape controls
        shape_clicked = None
        is_active_control_clicked = False

        for item in clicked_items:
            if isinstance(item, SmartShapeItem):
                shape_clicked = item
                break

        for item in clicked_items:
            if item in [self._active_shape_item, self._active_handles, self._active_properties_panel]:
                is_active_control_clicked = True
                break
            if self._active_properties_panel and item == self._active_properties_panel.popup_proxy:
                is_active_control_clicked = True
                break
            if self._active_shape_item and item and item.parentItem() == self._active_shape_item:
                is_active_control_clicked = True
                break

        if SHAPE_DEBUG:
            print(f"[CanvasScene] mousePressEvent at ({pos.x():.1f}, {pos.y():.1f}): "
                  f"shape_clicked={type(shape_clicked).__name__ if shape_clicked else None}, "
                  f"is_active_control_clicked={is_active_control_clicked}, "
                  f"tool={self.active_tool}", flush=True)

        if is_active_control_clicked:
            # Clicked active shape body, handle, or properties toolbar/popup card.
            # Do NOT deactivate! Route event to item/widgets natively.
            super().mousePressEvent(event)
            return

        if shape_clicked:
            # Clicked an inactive shape item
            self.activate_shape(shape_clicked)
            super().mousePressEvent(event)
            return

        # Clicked blank canvas -> deactivate active shape controls
        self.deactivate_active_shape()

        if self.active_tool == "eraser" and event.button() == Qt.MouseButton.LeftButton:
            self._is_erasing = True
            self.erase_selected_items()
            self.erase_items_at(event.scenePos())
            event.accept()
        elif self.active_tool == "lasso" and event.button() == Qt.MouseButton.LeftButton:
            self._lasso_points = [(pos.x(), pos.y())]
            path = QPainterPath()
            path.moveTo(pos)
            self._lasso_path_item = QGraphicsPathItem()
            lasso_pen = QPen(QColor("#3b82f6"), 1.5, Qt.PenStyle.DashLine)
            self._lasso_path_item.setPen(lasso_pen)
            self._lasso_path_item.setBrush(QBrush(QColor(59, 130, 246, 25)))
            self._lasso_path_item.setPath(path)
            self._lasso_path_item.setZValue(9998)
            self.addItem(self._lasso_path_item)
            event.accept()
        elif self.active_tool == "shapes" and event.button() == Qt.MouseButton.LeftButton:
            self._shape_start_pos = pos
            shape_type = self.active_shape_type
            if shape_type in ["rectangle", "circle", "ellipse", "square"]:
                fit_data = {"bbox": (pos.x(), pos.y(), 0, 0)}
            elif shape_type in ["line", "arrow"]:
                fit_data = {"p1": (pos.x(), pos.y()), "p2": (pos.x(), pos.y())}
            else:
                fit_data = {}
                
            pen = QPen(QColor(self.pen_color), self.pen_width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            self._current_drawing_shape = SmartShapeItem(shape_type=shape_type, fit_data=fit_data, pen=pen)
            self.addItem(self._current_drawing_shape)
            event.accept()
        elif self.active_tool in ["pen", "highlighter"] and event.button() == Qt.MouseButton.LeftButton:
            self._stroke_start_pos = pos
            self._hold_last_pos = pos
            self._is_live_snapped = False
            self._snapped_shape_item = None

            self.stroke_processor.start_stroke(pos, pressure=1.0)
            
            self._current_painter_path = QPainterPath()
            self._current_painter_path.moveTo(pos)
            
            tool_name = self.active_tool
            color = self.highlighter_color if tool_name == "highlighter" else self.pen_color
            
            self._current_path_item = InkStroke(
                path=self._current_painter_path,
                tool_mode=tool_name,
                color=color,
                width=self.pen_width
            )
            self.addItem(self._current_path_item)
            if SHAPE_DEBUG:
                print(f"[HoldSnapTimer] Mouse Press -> Starting hold timer ({HOLD_DURATION_MS}ms)", flush=True)
            self._hold_snap_timer.start(HOLD_DURATION_MS)
            event.accept()
        else:
            if self.active_tool == "select" and event.button() == Qt.MouseButton.LeftButton:
                self._item_pos_before_drag.clear()
                for item in self.selectedItems():
                    iid = getattr(item, "item_id", None)
                    if iid:
                        self._item_pos_before_drag[iid] = QPointF(item.pos())
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        pos = event.scenePos()

        # Throttled collaborative cursor broadcasting (approx 25 fps)
        now = time.time()
        if now - self._last_cursor_emit_time > 0.04:
            self._last_cursor_emit_time = now
            self.cursor_collaborated_move.emit(pos.x(), pos.y())

        if self._is_erasing and self.active_tool == "eraser":
            self.erase_items_at(pos)
            event.accept()
        elif self.active_tool == "lasso" and self._lasso_path_item and self._lasso_points:
            self._lasso_points.append((pos.x(), pos.y()))
            path = QPainterPath()
            path.moveTo(QPointF(self._lasso_points[0][0], self._lasso_points[0][1]))
            for pt in self._lasso_points[1:]:
                path.lineTo(QPointF(pt[0], pt[1]))
            self._lasso_path_item.setPath(path)
            event.accept()
        elif self.active_tool == "shapes" and hasattr(self, '_shape_start_pos') and self._shape_start_pos:
            st = self.active_shape_type
            if st in ["rectangle", "circle", "ellipse", "square"]:
                x = min(pos.x(), self._shape_start_pos.x())
                y = min(pos.y(), self._shape_start_pos.y())
                w = abs(pos.x() - self._shape_start_pos.x())
                h = abs(pos.y() - self._shape_start_pos.y())
                if st in ["circle", "square"]:
                    side = max(w, h)
                    w, h = side, side
                self._current_drawing_shape.fit_data["bbox"] = (x, y, w, h)
            elif st in ["line", "arrow"]:
                self._current_drawing_shape.fit_data["p2"] = (pos.x(), pos.y())
                
            self._current_drawing_shape._init_geometry_from_fit()
            self._current_drawing_shape.update_path()
            event.accept()
        elif self._current_path_item and self._current_painter_path:
            self.stroke_processor.add_point(pos, pressure=1.0)

            # Check hold distance
            dist_moved = math.hypot(pos.x() - self._hold_last_pos.x(), pos.y() - self._hold_last_pos.y())
            if dist_moved > HOLD_MOVE_THRESHOLD_PX:
                if SHAPE_DEBUG:
                    print(f"[HoldSnapTimer] Mouse Move ({dist_moved:.2f}px > {HOLD_MOVE_THRESHOLD_PX}px) -> Resetting hold timer ({HOLD_DURATION_MS}ms)", flush=True)
                self._hold_last_pos = pos
                self._hold_snap_timer.start(HOLD_DURATION_MS)

                # Revert live snap if user continues drawing
                if self._is_live_snapped:
                    if self._snapped_shape_item and self._snapped_shape_item.scene() == self:
                        self.deactivate_active_shape()
                        self.removeItem(self._snapped_shape_item)
                    self._snapped_shape_item = None
                    self._is_live_snapped = False
                    if self._current_path_item.scene() != self:
                        self.addItem(self._current_path_item)

            if not self._is_live_snapped:
                if self.active_tool == "highlighter" and self._stroke_start_pos:
                    snapped_pos = QPointF(pos.x(), self._stroke_start_pos.y())
                    new_path = QPainterPath()
                    new_path.moveTo(self._stroke_start_pos)
                    new_path.lineTo(snapped_pos)
                    self._current_path_item.setPath(new_path)
                else:
                    self._current_painter_path.lineTo(pos)
                    self._current_path_item.setPath(self._current_painter_path)
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._hold_snap_timer.stop()

        if self._is_erasing:
            self._is_erasing = False
            event.accept()
        elif self.active_tool == "lasso" and self._lasso_path_item:
            if self._lasso_path_item.scene() == self:
                self.removeItem(self._lasso_path_item)
            self._lasso_path_item = None
            
            if len(self._lasso_points) >= 3:
                # Find all items enclosed by the lasso polygon
                selected = []
                for item in self.items():
                    if item.scene() == self and hasattr(item, "to_dict") and not isinstance(item, (PenechoLassoOverlay, ShapeResizeHandles, RemoteCollaboratorCursor)):
                        center = item.sceneBoundingRect().center()
                        if point_in_polygon(center.x(), center.y(), self._lasso_points):
                            selected.append(item)
                if selected:
                    # Mark items as Qt-selected so selectedItems() works for video gen, etc.
                    self.clearSelection()
                    for item in selected:
                        item.setSelected(True)
                    # Store on scene for easy retrieval by lasso-video flow
                    self._last_lasso_items = selected
                    overlay = PenechoLassoOverlay(self._lasso_points, selected)
                    self.addItem(overlay)
                else:
                    self._last_lasso_items = []
            self._lasso_points = []
            event.accept()
        elif self.active_tool == "shapes" and hasattr(self, '_shape_start_pos') and self._shape_start_pos:
            shape_item = self._current_drawing_shape
            self.activate_shape(shape_item)
            self._shape_start_pos = None
            self._current_drawing_shape = None
            self.scene_changed.emit()
            if not self._is_remote_event and shape_item and hasattr(shape_item, "to_dict"):
                self.item_collaborated_add.emit(shape_item.to_dict())
            event.accept()
        elif self._current_path_item:
            if self._is_live_snapped and self._snapped_shape_item:
                self._current_path_item = None
                self._current_painter_path = None
                self._stroke_start_pos = None
                event.accept()
                return

            pos = event.scenePos()
            self.stroke_processor.add_point(pos, pressure=1.0)
            
            tool_name = self.active_tool
            color = self.highlighter_color if tool_name == "highlighter" else self.pen_color
            
            # process_stroke on release always produces a handwriting item (no snapping).
            # Shape snapping only happens in _on_hold_snap_timeout.
            final_item = self.stroke_processor.process_stroke(
                color=color,
                width=self.pen_width,
                tool_mode=tool_name
            )
            
            self._finalize_ink_stroke(final_item, tool_name)

            self._current_path_item = None
            self._current_painter_path = None
            self._stroke_start_pos = None
            event.accept()
        else:
            super().mouseReleaseEvent(event)
            if self.active_tool == "select" and self._item_pos_before_drag:
                for item in self.selectedItems():
                    iid = getattr(item, "item_id", None)
                    if iid and iid in self._item_pos_before_drag:
                        old_pos = self._item_pos_before_drag[iid]
                        if item.pos() != old_pos:
                            if not self._is_remote_event and hasattr(item, "to_dict"):
                                self.item_collaborated_update.emit(item.to_dict())
                self._item_pos_before_drag.clear()

    def clear_ocr_in_flight(self):
        self._ocr_in_flight = False

    def _on_auto_convert_ink(self):
        # Delegate manual trigger to the same canonical path
        self.trigger_ai_on_dirty_ink()

    def _render_strokes_base64(self, strokes: list) -> str:
        import base64
        from PyQt6.QtGui import QImage, QPainter, QColor, QPen
        from PyQt6.QtWidgets import QStyleOptionGraphicsItem
        from PyQt6.QtCore import QBuffer, QIODevice

        if not strokes:
            return ""

        rect = strokes[0].sceneBoundingRect()
        for s in strokes[1:]:
            rect = rect.united(s.sceneBoundingRect())

        rect = rect.adjusted(-20, -20, 20, 20)
        w = max(60, int(rect.width()))
        h = max(60, int(rect.height()))

        img = QImage(w, h, QImage.Format.Format_ARGB32)
        img.fill(QColor("#ffffff"))

        painter = QPainter(img)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.translate(-rect.left(), -rect.top())

        for s in strokes:
            if hasattr(s, "path") and callable(s.path):
                # Always render high-contrast black ink on white background for 100% OCR accuracy
                p_width = 3.0
                if hasattr(s, "pen") and callable(s.pen):
                    p_width = max(2.5, s.pen().widthF())
                stroke_pen = QPen(QColor("#000000"), p_width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
                painter.setPen(stroke_pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                scene_path = s.sceneTransform().map(s.path()) if hasattr(s, "sceneTransform") else s.path()
                painter.drawPath(scene_path)
            else:
                s.paint(painter, QStyleOptionGraphicsItem(), None)

        painter.end()

        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        img.save(buffer, "PNG")
        return base64.b64encode(buffer.data().data()).decode("utf-8")

    def _on_auto_ai_timeout(self):
        """Fires in PenEcho Auto-AI mode after post-stroke delay."""
        self.trigger_ai_on_dirty_ink(is_auto_check=True)

    def trigger_ai_on_dirty_ink(self, prompt: str = "", is_auto_check: bool = False) -> bool:
        """Explicitly triggers PenEcho Feather AI on the latest ink strokes or selection."""
        import uuid
        from shared.contracts.recognition import RecognitionRequest
        from app.services.recognition.stroke_grouper import StrokeData
        import time

        if self._ocr_in_flight:
            return False

        valid_strokes = [s for s in self._recent_ink_strokes if s.scene() == self]
        
        # Check if user has strokes selected with lasso or selection tool
        from PyQt6.QtWidgets import QGraphicsPathItem
        selected = [it for it in self.selectedItems() if isinstance(it, QGraphicsPathItem) and it.scene() == self]
        
        is_explicit_selection = False
        if selected:
            valid_strokes = selected
            is_explicit_selection = True
        elif not valid_strokes:
            # Fallback
            all_paths = [it for it in self.items() if isinstance(it, QGraphicsPathItem) and it.scene() == self]
            if all_paths:
                valid_strokes = all_paths[-15:]
                is_explicit_selection = True

        if not valid_strokes:
            self.auto_ai_failed.emit("No handwriting or ink found on canvas.")
            return False

        if is_explicit_selection:
            stroke_datas = []
            for s in valid_strokes:
                if not hasattr(s, "item_id"):
                    s.item_id = str(uuid.uuid4())
                rect = s.sceneBoundingRect()
                now_ms = time.time() * 1000.0
                stroke_datas.append(StrokeData(
                    stroke_id=s.item_id, x=rect.x(), y=rect.y(), w=rect.width(), h=rect.height(),
                    start_ts=now_ms, end_ts=now_ms
                ))
            group = self.stroke_grouper.create_explicit_group(stroke_datas, board_id=self.get_active_board_id())
        else:
            group_id = self.stroke_grouper.active_group_id
            if group_id and group_id in self.stroke_grouper.groups:
                group = self.stroke_grouper.groups[group_id]
                valid_strokes = [s for s in self.items() if hasattr(s, "item_id") and s.item_id in group.stroke_ids and s.scene() == self]
            else:
                self.auto_ai_failed.emit("No active ink group found.")
                return False

        if not valid_strokes:
            self.auto_ai_failed.emit("No valid strokes in the active group.")
            return False

        if prompt:
            # We treat prompt as a raw string bypass (not OCR)
            target_pos = QPointF(group.bbox.x + group.bbox.width + 35, group.bbox.y)
            self.recognition_requested.emit(prompt, target_pos)
            return True

        b64_img = self._render_strokes_base64(valid_strokes)
        target_pos = QPointF(group.bbox.x + group.bbox.width + 35, group.bbox.y)

        req = RecognitionRequest(
            request_id=str(uuid.uuid4()),
            board_id=self.get_active_board_id(),
            notebook_id=self.notebook_id,
            attempt_id=getattr(self.parent(), "current_attempt_id", None) if hasattr(self, "parent") and self.parent() else None,
            canvas_revision=self.revision,
            group_id=group.id,
            group_revision=group.revision,
            source_stroke_ids=group.stroke_ids,
            group_bbox=group.bbox,
            image_b64=b64_img,
            is_auto_check=is_auto_check,
        )

        self._ocr_in_flight = True
        # Consume only the submitted buffer entries. Scene ink remains intact,
        # so retry is still possible by selecting it, while future recognition
        # cannot accidentally include an older equation.
        submitted_ids = set(group.stroke_ids)
        self._recent_ink_strokes = [
            stroke for stroke in self._recent_ink_strokes
            if getattr(stroke, "item_id", None) not in submitted_ids
        ]
        self.recognition_requested.emit(req, target_pos)
        return True

    def highlight_strokes_by_id(self, item_ids: list, is_error: bool = False):
        from PyQt6.QtGui import QColor, QPen
        from PyQt6.QtWidgets import QGraphicsTextItem
        from PyQt6.QtCore import QRectF

        bounding_rect = QRectF()

        for item in self.items():
            if hasattr(item, "item_id") and item.item_id in item_ids:
                if hasattr(item, "setPen"):
                    pen = item.pen()
                    # Do not modify original ink color permanently for mistakes as per requirements, 
                    # but we can do a subtle highlight or leave it. We'll leave original color 
                    # and rely purely on the issue marker UI as specified.
                    # Restoring original color if it was changed before is complex without tracking, 
                    # but to obey "never delete original handwriting", we add an explicit UI marker.
                    pass
                if hasattr(item, "sceneBoundingRect"):
                    bounding_rect = bounding_rect.united(item.sceneBoundingRect())

        if not bounding_rect.isEmpty():
            from PyQt6.QtWidgets import QGraphicsItem
            from PyQt6.QtGui import QPainter, QBrush
            from PyQt6.QtCore import QRectF, Qt

            # Remove old markers that overlap the bounding box
            check_rect = bounding_rect.adjusted(-50, -50, 50, 50)
            for item in self.items():
                if item.__class__.__name__ == "IssueMarkerItem":
                    if item.sceneBoundingRect().intersects(check_rect):
                        self.removeItem(item)
            
            class IssueMarkerItem(QGraphicsItem):
                def __init__(self, is_error: bool):
                    super().__init__()
                    self.is_error = is_error
                    self.setZValue(100)
                    
                def boundingRect(self):
                    return QRectF(-10, -10, 20, 20)
                    
                def paint(self, painter: QPainter, option, widget=None):
                    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                    if self.is_error:
                        # Amber outlined circle with exclamation mark
                        painter.setPen(QPen(QColor("#d97706"), 2))
                        painter.setBrush(QBrush(QColor(253, 230, 138, 100))) # Light amber fill
                        painter.drawEllipse(-8, -8, 16, 16)
                        
                        painter.setPen(QPen(QColor("#d97706"), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                        painter.drawLine(0, -4, 0, 2)
                        painter.drawPoint(0, 5)
                    else:
                        # Muted green outlined check
                        painter.setPen(QPen(QColor("#16a34a"), 2))
                        painter.setBrush(QBrush(QColor(187, 247, 208, 100))) # Light green fill
                        painter.drawEllipse(-8, -8, 16, 16)
                        
                        painter.setPen(QPen(QColor("#16a34a"), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                        painter.drawLine(-3, 0, -1, 3)
                        painter.drawLine(-1, 3, 4, -3)

            marker = IssueMarkerItem(is_error)
            marker.setPos(bounding_rect.topRight() + QPointF(10, 0))
            self.addItem(marker)
            
            # Fade out success markers after a few seconds
            if not is_error:
                from PyQt6.QtCore import QTimer
                QTimer.singleShot(3000, lambda m=marker: (self.removeItem(m) if m.scene() else None))
