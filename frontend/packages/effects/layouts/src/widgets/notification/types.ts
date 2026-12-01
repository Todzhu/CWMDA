interface NotificationItem {
  id: number | string;
  avatar: string;
  date: string;
  isRead?: boolean;
  message: string;
  title: string;
  // 扩展字段：用于跳转
  relatedType?: 'cloud_tool' | 'report' | 'sc_pipeline' | null;
  relatedId?: number | null;
  msgType?: 'task_completed' | 'task_failed';
  /**
   * 跳转链接，可以是路由路径或完整 URL
   * @example '/dashboard' 或 'https://example.com'
   */
  link?: string;
  query?: Record<string, any>;
  state?: Record<string, any>;
}

export type { NotificationItem };
