import csv
import json
import os
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[3] / 'tools/scRNA/roe/scripts/roe.R'
ROWS = [('01', '01'), ('01', '01'), ('1', '1'), ('1', '2'), ('2', '2'), ('2', '01')]


@pytest.fixture(scope='module')
def rscript():
    config = json.loads((SCRIPT.parents[1] / 'docs/roe_tool_config.json').read_text(encoding='utf-8'))
    runtime = config['basic_info']['env_config']
    configured = Path(runtime['conda_path']).parents[1] / 'envs' / runtime['env_name'] / 'bin/Rscript'
    if configured.is_file():
        return str(configured)
    executable = shutil.which('Rscript')
    if executable:
        check = '''
        packages <- c('tidyverse', 'optparse', 'readxl', 'data.table', 'RColorBrewer', 'jsonlite')
        quit(status=!all(sapply(packages, requireNamespace, quietly=TRUE)))
        '''
        if subprocess.run([executable, '--vanilla', '-e', check]).returncode == 0:
            return executable
    pytest.skip('ROE requires its analysis R environment')


@pytest.fixture(scope='module', params=['csv', 'tsv', 'xls', 'xlsx'])
def roe_result(tmp_path_factory, request, rscript):
    work = tmp_path_factory.mktemp('roe_labels')
    ext = request.param
    path = work / f'input.{ext}'
    source = path if ext in {'csv', 'tsv'} else work / 'input.csv'
    with source.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream, delimiter='\t' if ext == 'tsv' else ',')
        writer.writerow(['celltype', 'group'])
        writer.writerows(ROWS)
    if ext in {'xls', 'xlsx'}:
        make_excel = """
        if (!requireNamespace('WriteXLS', quietly=TRUE)) quit(status=77)
        args <- commandArgs(TRUE)
        labels <- read.csv(args[1], colClasses='character')
        WriteXLS::WriteXLS(labels, args[2], AllText=TRUE)
        """
        result = subprocess.run([rscript, '--vanilla', '-e', make_excel, str(source), str(path)], cwd=work)
        if result.returncode == 77:
            pytest.skip('Creating the Excel test workbook requires WriteXLS')
        result.check_returncode()

    output = work / 'results'
    subprocess.run(
        [rscript, '--vanilla', str(SCRIPT), '--data_input', str(path), '--outdir', str(output),
         '--show_value', 'FALSE', '--show_symbol', 'FALSE', '--legend_position', 'none', '--x_angle', '0'],
        cwd=work, env={**os.environ, 'OPENBLAS_NUM_THREADS': '1'}, check=True,
    )
    return output


def test_roe_exports_preserve_distinct_labels_and_ratios(roe_result):
    observed = Counter(ROWS)
    labels = {'01', '1', '2'}
    pairs = {(cell, group) for cell in labels for group in labels}
    for name, delimiter in [('observed_counts.csv', ','), ('ROE.csv', ','), ('ROE.xls', '\t')]:
        with (roe_result / name).open(encoding='utf-8', newline='') as stream:
            rows = list(csv.DictReader(stream, delimiter=delimiter))
        assert len(rows) == len(pairs)
        assert {(row['celltype'], row['group']) for row in rows} == pairs
        for row in rows:
            cell, group = row['celltype'], row['group']
            n = observed[cell, group]
            if name == 'observed_counts.csv':
                assert int(row['Freq']) == n
            else:
                n_cell = sum(observed[cell, g] for g in labels)
                n_group = sum(observed[c, group] for c in labels)
                assert float(row['Roe']) == pytest.approx(n * len(ROWS) / (n_cell * n_group))


def test_roe_heatmap_retains_both_axes_labels(roe_result):
    pdfium = pytest.importorskip('pypdfium2')
    with pdfium.PdfDocument(roe_result / 'ROE.pdf') as pdf:
        text = pdf[0].get_textpage().get_text_bounded()
    assert Counter(text.split()) == {'01': 2, '1': 2, '2': 2}
