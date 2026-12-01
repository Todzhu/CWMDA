from fastapi import APIRouter, Depends, Request, Response

from backend.app.singlecellLab.service import authenticate, proxy, set_session_cookie, verify_write_origin
from backend.common.response.response_schema import ResponseModel, response_base
from backend.common.security.jwt import DependsJwtAuth, get_token
from backend.core.conf import settings

router = APIRouter(tags=['单细胞实验室'])


@router.post(
    f'{settings.FASTAPI_API_V1_PATH}/singlecell-lab/session',
    summary='接入单细胞实验室',
    dependencies=[DependsJwtAuth, Depends(verify_write_origin)],
)
async def create_session(request: Request, response: Response) -> ResponseModel:
    token = get_token(request)
    user = await authenticate(token)
    set_session_cookie(request, response, token)
    return response_base.success(data={'user_id': user.id})


@router.api_route('/singlecell-lab/{path:path}', methods=['GET', 'HEAD', 'POST'], include_in_schema=False)
async def lab_proxy(request: Request, path: str) -> Response:
    return await proxy(request, path)
