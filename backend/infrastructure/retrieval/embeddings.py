"""Subject retrieval embeddings: unavailable means unavailable, never pseudo vectors."""
import math


class EmbeddingUnavailable(RuntimeError):
    pass


class SubjectEmbeddings:
    def __init__(self, api_key=None, client=None, dimensions=3072):
        self.dimensions = dimensions
        self.client = client
        self._available = client is not None
        self.failure_reason = None
        if client is None and api_key:
            try:
                import google.generativeai as genai
                genai.configure(api_key=api_key)
                self.client = genai
                self._available = True
            except Exception as error:
                self.failure_reason = str(error)

    def _embed(self, content):
        if not self._available:
            raise EmbeddingUnavailable('Subject embedding provider is unavailable')
        try:
            result = self.client.embed_content(model='models/gemini-embedding-2',
                content=content, task_type='retrieval_document')['embedding']
            vectors = result if isinstance(content, list) else [result]
            if len(vectors) != (len(content) if isinstance(content, list) else 1):
                raise ValueError('Embedding count mismatch')
            for vector in vectors:
                if len(vector) != self.dimensions or not all(isinstance(n, (int,float)) and math.isfinite(n) for n in vector):
                    raise ValueError('Invalid embedding dimensions or values')
            return result
        except Exception as error:
            self._available = False
            self.failure_reason = str(error)
            raise EmbeddingUnavailable('Subject embedding request failed') from error

    def embed_text(self, text):
        return self._embed(text)

    def embed_batch(self, texts):
        return self._embed(texts)
