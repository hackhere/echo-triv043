"""B9 · API routes, grouped by area. Each file is a FastAPI APIRouter mounted under /api.

system.py     GET /health · GET /auth/check · GET /stats · GET /gaps
documents.py  GET /documents · GET /documents/{id} · POST /documents · DELETE /documents/{id}
              POST /documents/{id}/discover
ask.py        POST /ask
echo.py       GET /alerts · PATCH /alerts/{id} · POST /echo-check
memory.py     GET /topics · GET /topics/{key} · GET /reviews · POST /reviews/{id}
"""
