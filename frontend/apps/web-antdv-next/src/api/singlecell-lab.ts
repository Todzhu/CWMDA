import { requestClient } from '#/api/request';

export function connectSinglecellLab() {
  return requestClient.post<{ user_id: number }>('/api/v1/singlecell-lab/session');
}
