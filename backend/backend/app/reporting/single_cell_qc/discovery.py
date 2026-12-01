import gzip
import re

from dataclasses import dataclass
from pathlib import Path
from typing import IO, Literal


FASTQ_SUFFIXES = ('.fastq.gz', '.fq.gz', '.fastq', '.fq')
PROJECT_NO_PATTERN = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_-]{1,127}$')
READ_PATTERNS = (
    re.compile(r'^(?P<prefix>.+?)(?P<separator>[._-])R(?P<read>[12])(?P<suffix>(?:[._-].*)?)$', re.IGNORECASE),
    re.compile(r'^(?P<prefix>.+?)(?P<separator>[._-])(?P<read>[12])(?P<suffix>(?:[._-].*)?)$'),
)
LANE_PATTERN = re.compile(r'(?:^|[._-])(L\d{3,4})(?:[._-]|$)', re.IGNORECASE)


class FastqDiscoveryError(ValueError):
    """Raised when a raw-data project cannot be resolved safely."""


@dataclass(frozen=True, slots=True)
class FastqFileSnapshot:
    path: str
    size: int
    mtime_ns: int
    read: Literal[1, 2]
    read_length: int

    def validate_unchanged(self) -> None:
        path = Path(self.path)
        try:
            stat = path.stat()
        except OSError as exc:
            raise FastqDiscoveryError(f'FASTQ 文件已不存在或不可访问：{path.name}') from exc
        if stat.st_size != self.size or stat.st_mtime_ns != self.mtime_ns:
            raise FastqDiscoveryError(f'FASTQ 文件在任务创建后发生变化：{path.name}')


@dataclass(frozen=True, slots=True)
class FastqPairSnapshot:
    pair_key: str
    lane: str | None
    r1: FastqFileSnapshot
    r2: FastqFileSnapshot


@dataclass(frozen=True, slots=True)
class SampleDiscoveryResult:
    sample_id: str
    valid: bool
    pairs: tuple[FastqPairSnapshot, ...]
    total_size: int
    r1_read_lengths: tuple[int, ...]
    r2_read_lengths: tuple[int, ...]
    errors: tuple[str, ...]

    @property
    def pair_count(self) -> int:
        return len(self.pairs)

    @property
    def lane_count(self) -> int:
        return len({pair.lane or pair.pair_key for pair in self.pairs})

    def to_public_dict(self) -> dict:
        return {
            'sample_id': self.sample_id,
            'valid': self.valid,
            'pair_count': self.pair_count,
            'lane_count': self.lane_count,
            'total_size': self.total_size,
            'r1_read_lengths': list(self.r1_read_lengths),
            'r2_read_lengths': list(self.r2_read_lengths),
            'errors': list(self.errors),
        }

    def to_snapshot_dict(self) -> dict:
        return {
            'sample_id': self.sample_id,
            'pairs': [
                {
                    'pair_key': pair.pair_key,
                    'lane': pair.lane,
                    'r1': {
                        'path': pair.r1.path,
                        'size': pair.r1.size,
                        'mtime_ns': pair.r1.mtime_ns,
                        'read': pair.r1.read,
                        'read_length': pair.r1.read_length,
                    },
                    'r2': {
                        'path': pair.r2.path,
                        'size': pair.r2.size,
                        'mtime_ns': pair.r2.mtime_ns,
                        'read': pair.r2.read,
                        'read_length': pair.r2.read_length,
                    },
                }
                for pair in self.pairs
            ],
        }


@dataclass(frozen=True, slots=True)
class LocatedProject:
    project_no: str
    path: Path
    year_root: Path

    def to_public_dict(self, samples: tuple[SampleDiscoveryResult, ...] = ()) -> dict:
        return {
            'project_no': self.project_no,
            'sample_count': len(samples),
            'valid_sample_count': sum(sample.valid for sample in samples),
            'total_size': sum(sample.total_size for sample in samples),
        }


def _strip_fastq_suffix(filename: str) -> str | None:
    lowered = filename.lower()
    for suffix in FASTQ_SUFFIXES:
        if lowered.endswith(suffix):
            return filename[: -len(suffix)]
    return None


def _parse_read_key(filename: str) -> tuple[str, Literal[1, 2], str | None] | None:
    stem = _strip_fastq_suffix(filename)
    if stem is None:
        return None
    for pattern in READ_PATTERNS:
        match = pattern.match(stem)
        if not match:
            continue
        read = int(match.group('read'))
        key = f"{match.group('prefix')}{match.group('separator')}{{read}}{match.group('suffix')}"
        lane_match = LANE_PATTERN.search(stem)
        lane = lane_match.group(1).upper() if lane_match else None
        return key, read, lane  # type: ignore[return-value]
    return None


def _open_fastq(path: Path) -> IO[str]:
    if path.name.lower().endswith('.gz'):
        return gzip.open(path, mode='rt', encoding='ascii', errors='strict')
    return path.open(mode='rt', encoding='ascii', errors='strict')


def _normalize_read_name(header: str) -> str:
    token = header.strip().split(maxsplit=1)[0]
    if token.startswith('@'):
        token = token[1:]
    return re.sub(r'/[12]$', '', token)


def _inspect_first_record(path: Path) -> tuple[str, int]:
    try:
        with _open_fastq(path) as handle:
            header = handle.readline().rstrip('\r\n')
            sequence = handle.readline().rstrip('\r\n')
            plus = handle.readline().rstrip('\r\n')
            quality = handle.readline().rstrip('\r\n')
    except (OSError, EOFError, UnicodeError, gzip.BadGzipFile) as exc:
        raise FastqDiscoveryError(f'FASTQ 文件无法读取：{path.name}') from exc
    if not header.startswith('@') or not plus.startswith('+') or not sequence or not quality:
        raise FastqDiscoveryError(f'FASTQ 首条记录格式不完整：{path.name}')
    if len(sequence) != len(quality):
        raise FastqDiscoveryError(f'FASTQ 序列与质量长度不一致：{path.name}')
    return _normalize_read_name(header), len(sequence)


class SingleCellRawDataLocator:
    def __init__(self, rawdata_root: str | Path, year_dir_glob: str = 'rawdata-sc-*') -> None:
        self.rawdata_root = Path(rawdata_root).expanduser().resolve()
        self.year_dir_glob = year_dir_glob

    @staticmethod
    def validate_project_no(project_no: str) -> str:
        normalized = str(project_no or '').strip()
        if not PROJECT_NO_PATTERN.fullmatch(normalized) or normalized in {'.', '..'}:
            raise FastqDiscoveryError('项目编号不合法')
        return normalized

    @staticmethod
    def _is_within(path: Path, root: Path) -> bool:
        return path == root or root in path.parents

    @staticmethod
    def _contains_fastq(project_path: Path) -> bool:
        try:
            return any(
                item.is_file() and _strip_fastq_suffix(item.name) is not None
                for sample_dir in project_path.iterdir()
                if sample_dir.is_dir()
                for item in sample_dir.rglob('*')
            )
        except OSError:
            return False

    def _safe_resolve(self, path: Path, allowed_root: Path) -> Path:
        try:
            resolved = path.resolve(strict=True)
        except OSError as exc:
            raise FastqDiscoveryError(f'数据路径不存在或不可访问：{path.name}') from exc
        if not self._is_within(resolved, allowed_root):
            raise FastqDiscoveryError(f'数据路径越出允许目录：{path.name}')
        return resolved

    def year_roots(self) -> tuple[Path, ...]:
        if not self.rawdata_root.is_dir():
            return ()
        roots: list[Path] = []
        for candidate in sorted(self.rawdata_root.glob(self.year_dir_glob), key=lambda item: item.name):
            try:
                resolved = self._safe_resolve(candidate, self.rawdata_root)
            except FastqDiscoveryError:
                continue
            if resolved.is_dir():
                roots.append(resolved)
        return tuple(roots)

    def list_projects(self, keyword: str | None = None, limit: int = 20) -> tuple[dict, ...]:
        normalized_keyword = str(keyword or '').strip().lower()
        bounded_limit = max(1, min(int(limit), 200))
        seen: set[str] = set()
        projects: list[dict] = []
        for root in reversed(self.year_roots()):
            try:
                candidates = sorted(root.iterdir(), key=lambda item: item.name, reverse=True)
            except OSError:
                continue
            for candidate in candidates:
                if candidate.name in seen or not PROJECT_NO_PATTERN.fullmatch(candidate.name):
                    continue
                if normalized_keyword and normalized_keyword not in candidate.name.lower():
                    continue
                try:
                    resolved = self._safe_resolve(candidate, root)
                except FastqDiscoveryError:
                    continue
                if not resolved.is_dir():
                    continue
                seen.add(candidate.name)
                projects.append({'project_no': candidate.name})
                if len(projects) >= bounded_limit:
                    return tuple(projects)
        return tuple(projects)

    def locate_project(self, project_no: str) -> LocatedProject:
        normalized = self.validate_project_no(project_no)
        matches: list[LocatedProject] = []
        for root in self.year_roots():
            candidate = root / normalized
            if not candidate.exists():
                continue
            resolved = self._safe_resolve(candidate, root)
            if resolved.is_dir():
                matches.append(LocatedProject(normalized, resolved, root))
        if len(matches) > 1:
            data_matches = [match for match in matches if self._contains_fastq(match.path)]
            if len(data_matches) == 1:
                matches = data_matches
        if not matches:
            raise FastqDiscoveryError('未找到单细胞原始数据项目')
        if len(matches) > 1:
            raise FastqDiscoveryError('项目在多个原始数据年度目录中重复存在')
        return matches[0]

    def discover_samples(self, project: LocatedProject) -> tuple[SampleDiscoveryResult, ...]:
        samples: list[SampleDiscoveryResult] = []
        try:
            candidates = sorted(project.path.iterdir(), key=lambda item: item.name)
        except OSError as exc:
            raise FastqDiscoveryError('项目目录不可读取') from exc
        for candidate in candidates:
            try:
                resolved = self._safe_resolve(candidate, project.year_root)
            except FastqDiscoveryError as exc:
                samples.append(SampleDiscoveryResult(candidate.name, False, (), 0, (), (), (str(exc),)))
                continue
            if resolved.is_dir() and not candidate.name.startswith('.'):
                samples.append(self._discover_sample(candidate.name, resolved, project.year_root))
        return tuple(samples)

    def _discover_sample(self, sample_id: str, sample_path: Path, allowed_root: Path) -> SampleDiscoveryResult:
        errors: list[str] = []
        keyed: dict[str, dict[int, tuple[Path, str | None]]] = {}
        try:
            files = sorted((item for item in sample_path.rglob('*') if item.is_file()), key=lambda item: str(item))
        except OSError as exc:
            return SampleDiscoveryResult(sample_id, False, (), 0, (), (), (f'样本目录不可读取：{exc}',))

        fastq_count = 0
        for file_path in files:
            if _strip_fastq_suffix(file_path.name) is None:
                continue
            fastq_count += 1
            try:
                resolved = self._safe_resolve(file_path, allowed_root)
            except FastqDiscoveryError as exc:
                errors.append(str(exc))
                continue
            parsed = _parse_read_key(file_path.name)
            if parsed is None:
                errors.append(f'无法识别 R1/R2：{file_path.name}')
                continue
            pair_key, read, lane = parsed
            slot = keyed.setdefault(pair_key, {})
            if read in slot:
                errors.append(f'配对键存在重复 R{read}：{pair_key}')
                continue
            slot[read] = (resolved, lane)

        if fastq_count == 0:
            errors.append('未找到 FASTQ 文件')

        pairs: list[FastqPairSnapshot] = []
        for pair_key in sorted(keyed):
            reads = keyed[pair_key]
            if 1 not in reads or 2 not in reads:
                missing = 'R1' if 1 not in reads else 'R2'
                errors.append(f'FASTQ 配对不完整，缺少 {missing}：{pair_key}')
                continue
            r1_path, r1_lane = reads[1]
            r2_path, r2_lane = reads[2]
            try:
                r1_name, r1_length = _inspect_first_record(r1_path)
                r2_name, r2_length = _inspect_first_record(r2_path)
                if r1_name != r2_name:
                    raise FastqDiscoveryError(f'R1/R2 首条 Read 名称不一致：{pair_key}')
                r1_stat = r1_path.stat()
                r2_stat = r2_path.stat()
            except (FastqDiscoveryError, OSError) as exc:
                errors.append(str(exc))
                continue
            pairs.append(
                FastqPairSnapshot(
                    pair_key=pair_key,
                    lane=r1_lane or r2_lane,
                    r1=FastqFileSnapshot(str(r1_path), r1_stat.st_size, r1_stat.st_mtime_ns, 1, r1_length),
                    r2=FastqFileSnapshot(str(r2_path), r2_stat.st_size, r2_stat.st_mtime_ns, 2, r2_length),
                )
            )

        return SampleDiscoveryResult(
            sample_id=sample_id,
            valid=bool(pairs) and not errors,
            pairs=tuple(pairs),
            total_size=sum(pair.r1.size + pair.r2.size for pair in pairs),
            r1_read_lengths=tuple(sorted({pair.r1.read_length for pair in pairs})),
            r2_read_lengths=tuple(sorted({pair.r2.read_length for pair in pairs})),
            errors=tuple(errors),
        )
