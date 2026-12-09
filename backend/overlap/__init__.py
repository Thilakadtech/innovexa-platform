"""IdeaLoop AI duplicate & overlap detection.

    from overlap import router, get_session, create_tables, find_similar
    app.include_router(router, prefix="/api/overlap")
    app.dependency_overrides[get_session] = my_get_session
    create_tables(engine)
"""
from .router import Viewer, get_session, get_viewer, router
from .service import clusters, explain, find_similar, link, merge, merge_preview, similar_to_idea
from .store import create_tables

__all__ = ["router", "get_session", "get_viewer", "Viewer", "create_tables", "find_similar", "similar_to_idea", "clusters",
           "explain", "merge_preview", "merge", "link"]
