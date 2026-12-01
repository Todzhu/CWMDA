import { createPipelineFileDownloadTicketApi } from '#/api/sc-pipeline';

/** 浏览器直连文件响应，避免将大文件加载进页面内存。 */
export async function downloadPipelineFile(url: string, filename: string) {
  const ticket = await createPipelineFileDownloadTicketApi(url);
  if (
    !/^\/api\/v1\/sc-pipeline\/\d+\/downloads\/[\w-]+$/.test(
      ticket.download_url,
    )
  ) {
    throw new Error('无效的下载地址');
  }
  const link = document.createElement('a');
  try {
    link.href = ticket.download_url;
    link.download = filename;
    document.body.append(link);
    link.click();
  } finally {
    link.remove();
  }
}
