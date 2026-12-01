import type { RouteRecordRaw } from 'vue-router';

const routes: RouteRecordRaw[] = [
  {
    name: 'ProjectInfo',
    path: '/project-info',
    component: () => import('#/views/projectInfo/index.vue'),
    meta: {
      icon: 'mdi:database-search-outline',
      order: 12,
      title: '项目信息',
      alwaysAccessible: true,
    },
  },
];

export default routes;
