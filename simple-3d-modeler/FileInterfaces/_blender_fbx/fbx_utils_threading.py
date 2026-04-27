"""Synchronous in-process shim for Blender's fbx_utils_threading.

Replaces ``MultiThreadedTaskConsumer.new_cpu_bound_cm`` with a context
manager that runs the supplied task function inline on the calling
thread. This project loads small meshes for which the original threaded
zlib decompression provides no meaningful speedup, and avoiding the
threaded version sidesteps Blender-specific machinery.

API surface mirrors the parts of Blender's fbx_utils_threading that
``parse_fbx`` uses; nothing else.
"""


class _SyncContext:
    def __init__(self, task_func):
        self._task_func = task_func

    def __enter__(self):
        return self._task_func

    def __exit__(self, exc_type, exc, tb):
        return False


class MultiThreadedTaskConsumer:
    @classmethod
    def new_cpu_bound_cm(cls, task_func):
        return _SyncContext(task_func)
