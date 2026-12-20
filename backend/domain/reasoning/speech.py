"""Pure rule-based math-to-speech translation, shared with media."""
import re
from typing import Tuple, List

class _LatexToSpeech:
    """
    Lightweight, rule-based translator for mathematical LaTeX -> spoken English.
    Translates mathematical notation, derivatives, fractions, powers, and
    symbols into fluent, conversational speech suitable for educational narration.
    """

    @classmethod
    def extract_annotations(cls, latex: str) -> Tuple[str, List[str]]:
        """
        Extract text commentary like '\\text{(differentiate y^2 with respect to y)}'
        returning the cleaned math string and the list of commentary sentences.
        """
        notes: List[str] = []
        
        def _replace_text(m: re.Match) -> str:
            content = m.group(1).strip()
            # Strip outer parens from notes like (note)
            cleaned_note = re.sub(r"^\((.+)\)$", r"\1", content).strip()
            if cleaned_note and len(cleaned_note) > 3:
                # Capitalize first letter and ensure ending period
                cleaned_note = cleaned_note[0].upper() + cleaned_note[1:]
                if not cleaned_note.endswith((".", "!", "?")):
                    cleaned_note += "."
                notes.append(cleaned_note)
            return " "

        math_without_notes = re.sub(
            r"\\text\{([^{}]+)\}",
            _replace_text,
            latex
        )
        return math_without_notes, notes

    @classmethod
    def translate(cls, latex: str) -> str:
        """Convert a LaTeX math string to a speakable English description."""
        math_str, notes = cls.extract_annotations(latex)
        result = math_str.strip()

        # Specific calculus patterns first
        result = re.sub(r"\\frac\{d\}\{d([a-zA-Z])\}", r"the derivative with respect to \1 of", result)
        result = re.sub(r"\\frac\{d([a-zA-Z])\}\{d([a-zA-Z])\}", r"d \1 by d \2", result)
        result = re.sub(r"\\frac\{\\partial\}\{\\partial([a-zA-Z])\}", r"the partial derivative with respect to \1 of", result)
        result = re.sub(r"\\frac\{\\partial([a-zA-Z])\}\{\\partial([a-zA-Z])\}", r"partial \1 by partial \2", result)

        # Standard fractions
        result = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"\1 over \2", result)

        # Roots
        result = re.sub(r"\\sqrt\[([^\]]+)\]\{([^{}]+)\}", r"the \1th root of \2", result)
        result = re.sub(r"\\sqrt\{([^{}]+)\}", r"the square root of \1", result)
        result = re.sub(r"\\sqrt\s+([A-Za-z0-9])", r"the square root of \1", result)

        # Common powers
        result = re.sub(r"\^\{2\}|\^2", " squared", result)
        result = re.sub(r"\^\{3\}|\^3", " cubed", result)
        result = re.sub(r"\^\{([^{}]+)\}", r" to the power of \1", result)
        result = re.sub(r"\^([a-zA-Z0-9])", r" to the power \1", result)

        # Subscripts
        result = re.sub(r"_\{([^{}]+)\}", r" sub \1", result)
        result = re.sub(r"_([a-zA-Z0-9])", r" sub \1", result)

        # Integrals and sums
        result = re.sub(r"\\int_\{([^{}]+)\}\^\{([^{}]+)\}", r"the integral from \1 to \2 of", result)
        result = re.sub(r"\\int", "the integral of", result)
        result = re.sub(r"\\sum_\{([^{}]+)\}\^\{([^{}]+)\}", r"the sum from \1 to \2 of", result)
        result = re.sub(r"\\sum", "the sum of", result)
        result = re.sub(r"\\lim_\{([^{}]+)\}", r"the limit as \1 of", result)

        # Operators & relations
        result = re.sub(r"\\pm", "plus or minus", result)
        result = re.sub(r"\\mp", "minus or plus", result)
        result = re.sub(r"\\times", " times ", result)
        result = re.sub(r"\\cdot", " times ", result)
        result = re.sub(r"\\div", " divided by ", result)
        result = re.sub(r"\\leq", " is less than or equal to ", result)
        result = re.sub(r"\\geq", " is greater than or equal to ", result)
        result = re.sub(r"\\neq", " is not equal to ", result)
        result = re.sub(r"\\approx", " is approximately ", result)
        result = re.sub(r"\\to|\\rightarrow", " approaches ", result)
        result = re.sub(r"\\infty", "infinity", result)
        result = re.sub(r"\\forall", "for all", result)
        result = re.sub(r"\\exists", "there exists", result)
        result = re.sub(r"\\in", " in ", result)
        result = re.sub(r"\\notin", " not in ", result)
        result = re.sub(r"\\subset", " is a subset of ", result)
        result = re.sub(r"\\cup", " union ", result)
        result = re.sub(r"\\cap", " intersection ", result)
        result = re.sub(r"\\sin", " sine ", result)
        result = re.sub(r"\\cos", " cosine ", result)
        result = re.sub(r"\\tan", " tangent ", result)

        # Equal sign to spoken form
        result = re.sub(r"\s*=\s*", " equals ", result)
        result = re.sub(r"\s*\+\s*", " plus ", result)
        result = re.sub(r"\s*-\s*", " minus ", result)

        # Greek symbols
        greek = {
            r"\\alpha": "alpha", r"\\beta": "beta", r"\\gamma": "gamma",
            r"\\delta": "delta", r"\\epsilon": "epsilon", r"\\theta": "theta",
            r"\\lambda": "lambda", r"\\mu": "mu", r"\\pi": "pi",
            r"\\sigma": "sigma", r"\\omega": "omega", r"\\Delta": "delta",
        }
        for pat, spoken in greek.items():
            result = re.sub(pat, spoken, result)

        # Strip remaining markup
        result = re.sub(r"\\(left|right|big|Big|bigg|Bigg)", "", result)
        result = re.sub(r"\\boxed\{([^{}]+)\}", r"\1", result)
        result = re.sub(r"\\(mathrm|mathbf|mathit|mathbb|mathcal|operatorname)\{([^{}]+)\}", r"\2", result)
        result = re.sub(r"[&\\\\]", " ", result)
        result = re.sub(r"\$+", "", result)
        result = re.sub(r"\\[a-zA-Z]+\*?", "", result)
        result = re.sub(r"[{}]", "", result)

        # Clean spacing
        result = re.sub(r"\s{2,}", " ", result).strip()

        # If we had notes extracted, attach them as natural commentary
        if notes:
            return " ".join(notes) + f" That gives: {result}" if result else " ".join(notes)

        return result
