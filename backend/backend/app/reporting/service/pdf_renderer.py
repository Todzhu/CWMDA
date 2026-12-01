import os
import shutil
import uuid
from pathlib import Path

PDF_PRINT_STYLE = """
.tocify,
.tocify-extend-page,
#TOC,
nav[role="doc-toc"] {
  display: none !important;
}
* {
  box-sizing: border-box !important;
}
html,
body {
  margin: 0 !important;
  padding: 0 !important;
  width: 1200px !important;
  max-width: 1200px !important;
  font-family: "Noto Sans CJK SC", "Noto Sans CJK", "Microsoft YaHei", "WenQuanYi Micro Hei", Arial, sans-serif !important;
}
body {
  padding: 0 !important;
  background: #fff !important;
}
.container,
.container-fluid,
.main-container {
  width: 1200px !important;
  max-width: 1200px !important;
}
.row {
  margin-left: 0 !important;
  margin-right: 0 !important;
}
.toc-content,
.col-xs-12,
.col-sm-8,
.col-md-9 {
  float: none !important;
  width: 100% !important;
  max-width: 100% !important;
  padding-left: 30px !important;
  padding-right: 30px !important;
}
img,
svg,
canvas,
iframe,
.html-widget,
.html-fill-item,
.plotly,
table {
  max-width: 100% !important;
}
img,
svg,
canvas,
iframe,
.html-widget,
.html-fill-item {
  page-break-inside: avoid !important;
  break-inside: avoid !important;
}
iframe {
  min-height: 650px !important;
}
.slick-slider,
.slick-list,
.slick-track {
  width: 100% !important;
  max-width: 100% !important;
  min-height: 650px !important;
  transform: none !important;
}
.slickR,
.slick-slider {
  clear: both !important;
  display: block !important;
  float: none !important;
  height: 650px !important;
  min-height: 650px !important;
  overflow: hidden !important;
  position: relative !important;
  page-break-inside: avoid !important;
  break-inside: avoid !important;
}
.slick-list {
  overflow: visible !important;
}
.slick-track::before,
.slick-track::after {
  display: none !important;
}
.slick-slide {
  float: none !important;
  width: 100% !important;
  height: 650px !important;
  min-height: 650px !important;
}
.slick-slide:not(.slick-current):not(.slick-active) {
  display: none !important;
}
.slick-arrow {
  display: none !important;
}
.slick-slide img,
.slick-slide image {
  display: block !important;
  width: 95% !important;
  height: 600px !important;
  max-height: none !important;
  object-fit: contain !important;
  margin-left: auto !important;
  margin-right: auto !important;
}
h1,
h2,
h3,
h4,
h5,
h6,
p,
table {
  page-break-inside: auto !important;
  break-inside: auto !important;
}
@page {
  size: 1200px 1697px;
  margin: 0;
}
"""

_SLICK_SLIDER_CLEANUP_JS = """
() => {
  document.querySelectorAll('.slick-slider').forEach((slider) => {
    const slides = Array.from(slider.querySelectorAll('.slick-slide'));
    const visible = slides.find((slide) => slide.classList.contains('slick-current'))
      || slides.find((slide) => slide.classList.contains('slick-active'))
      || slides[0];
    slides.forEach((slide) => {
      if (slide !== visible) slide.remove();
    });
  });
}
"""


def render_html_pdf(
    report_html: str | Path,
    pdf_path: str | Path,
    *,
    print_style: str | None = None,
    prepare_for_print: bool = False,
) -> Path:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError('服务端未安装 Playwright，无法生成 PDF') from exc
    source = Path(report_html).resolve()
    destination = Path(pdf_path).resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f'.{destination.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp')
    executable_path = (
        shutil.which('chromium')
        or shutil.which('chromium-browser')
        or shutil.which('google-chrome')
        or shutil.which('google-chrome-stable')
    )
    launch_options: dict = {'args': ['--no-sandbox', '--disable-dev-shm-usage']}
    if executable_path:
        launch_options['executable_path'] = executable_path
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(**launch_options)
            try:
                page = browser.new_page(viewport={'width': 1200, 'height': 1697}, device_scale_factor=1)
                page.goto(source.as_uri(), wait_until='networkidle', timeout=120_000)
                if print_style:
                    page.add_style_tag(content=print_style)
                if prepare_for_print:
                    page.evaluate(_SLICK_SLIDER_CLEANUP_JS)
                    page.wait_for_timeout(1500)
                page.pdf(
                    path=str(temporary),
                    width='1200px',
                    height='1697px',
                    print_background=True,
                    prefer_css_page_size=True,
                    display_header_footer=False,
                    margin={'top': '0', 'right': '0', 'bottom': '0', 'left': '0'},
                )
            finally:
                browser.close()
        if not temporary.is_file() or temporary.stat().st_size < 1000:
            raise RuntimeError('PDF 渲染结果无效')
        os.replace(temporary, destination)
        return destination
    finally:
        temporary.unlink(missing_ok=True)


def generate_report_pdf(report_html: str | Path, pdf_path: str | Path) -> Path:
    return render_html_pdf(
        report_html,
        pdf_path,
        print_style=PDF_PRINT_STYLE,
        prepare_for_print=True,
    )
