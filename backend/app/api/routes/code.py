"""Tool node Code mode: runtime facts for the editor and Test with sample state."""
from fastapi import APIRouter, Depends
from ...schemas.code import CodeEnvironmentBuild, CodeTest
from ..deps import code_environment_service, code_service, current_user, limit_body

router = APIRouter(prefix="/api", tags=["code"])

@router.get("/meta/runtime")
def runtime(user=Depends(current_user), svc=Depends(code_service)): return svc.runtime()

@router.post("/code/test", dependencies=[Depends(limit_body)])
async def test_code(body: CodeTest, user=Depends(current_user), svc=Depends(code_service)):
    return await svc.test(user["id"], body.source, body.state, body.node, body.timeout, body.language, body.environment_version_id)


@router.get("/code/environments")
def code_environments(user=Depends(current_user), svc=Depends(code_environment_service)):
    return svc.list(user["id"])


@router.get("/code/environments/admin")
def admin_code_environments(user=Depends(current_user), svc=Depends(code_environment_service)):
    return svc.list(user["id"], admin=True)


@router.post("/code/environments", status_code=202, dependencies=[Depends(limit_body)])
def build_code_environment(body: CodeEnvironmentBuild, user=Depends(current_user), svc=Depends(code_environment_service)):
    return svc.start(user["id"], body.name, body.language, body.packages)
