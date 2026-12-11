"""Persistent memory backends and their common interface."""

from aurix.memory.base import MemoryStore
from aurix.memory.factory import create_memory
from aurix.memory.hash_embedder import HashingEmbedder
from aurix.memory.retrieval import TextEmbedder, evaluate_retrieval, retrieve_memories
from aurix.memory.sqlite import SQLiteMemory
from aurix.memory.static_embedder import StaticEmbedder

__all__ = [
    "HashingEmbedder",
    "MemoryStore",
    "SQLiteMemory",
    "StaticEmbedder",
    "TextEmbedder",
    "create_memory",
    "evaluate_retrieval",
    "retrieve_memories",
]
