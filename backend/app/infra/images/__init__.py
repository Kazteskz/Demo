"""Единственное место работы с картинками: подготовка загруженных росписей."""

from app.infra.images.signature import SignatureError, read_signature

__all__ = ["SignatureError", "read_signature"]
