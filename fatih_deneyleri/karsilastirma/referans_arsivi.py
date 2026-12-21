"""Sabit Stereo-Restore sürümünü indir veya yerel ZIP'ten karşılaştırmaya hazırla."""
import argparse
import hashlib
import shutil
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


COMMIT = "1133b28d6189092ec4778c53e69c2a5e4ac4c401"
URL = f"https://codeload.github.com/RecepTakak/Stereo-Restore/zip/{COMMIT}"
PREFIX = "Stereo-Restore-main/"
DESTINATION = Path(__file__).resolve().parent / "references" / "Stereo-Restore-main.zip"
# Özgün arşivdeki 85 dosyanın sıralı göreli adlarını ve içeriklerini tanımlar.
TREE_SHA256 = "ce0072f3f9f6a4e49d4b815cb27267727ba2b76e53c1a8cbe4de36d152c1d111"


def checked_entries(archive):
    """GitHub'ın dala/commit'e göre değişen üst dizinini dosya içeriklerinden ayır."""
    files = [item for item in archive.infolist() if not item.is_dir()]
    if len(files) != 85 or sum(i.file_size for i in files) != 11702882:
        raise ValueError("Beklenen Stereo-Restore sürümünün dosya listesi uyuşmuyor.")
    roots = {item.filename.partition("/")[0] for item in files}
    if len(roots) != 1:
        raise ValueError("Arşivde tek bir üst dizin olmalı.")
    entries = sorted((item.filename.partition("/")[2], item) for item in files)
    digest = hashlib.sha256()
    for name, item in entries:
        digest.update(name.encode("utf-8") + b"\0" + hashlib.sha256(archive.read(item)).digest())
    if digest.hexdigest() != TREE_SHA256:
        raise ValueError(f"Arşiv içeriği {COMMIT} sürümüyle uyuşmuyor.")
    return entries


def verify_archive(path):
    """Tüm kod ve ölçüm dosyalarının içeriğini kullanmadan önce doğrula."""
    if not path.is_file():
        raise FileNotFoundError(f"{path} bulunamadı. Depo kökünde python -m karsilastirma.referans_arsivi çalıştırın.")
    with ZipFile(path) as archive:
        entries = checked_entries(archive)
        if any(item.filename != PREFIX + name for name, item in entries):
            raise ValueError("ZIP yerleşimini hazırlamak için referans_arsivi --source ile bu dosyayı verin.")


def prepare(source, destination):
    """Yazarların içeriklerini koruyarak arşive okuyucuların beklediği üst adı ver."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        folder = Path(temp)
        if source is None:
            source = folder / "upstream.zip"
            try:
                with urllib.request.urlopen(URL, timeout=60) as response, source.open("wb") as out:
                    shutil.copyfileobj(response, out)
            except urllib.error.URLError as error:
                raise SystemExit("Uzak sürüm alınamadı. Depodaki arşivi geri yükleyin veya "
                                 "--source ile özgün Stereo-Restore ZIP dosyasını verin.") from error
        normalized = folder / "normalized.zip"
        with ZipFile(source) as upstream:
            entries = checked_entries(upstream)
            if all(item.filename == PREFIX + name for name, item in entries):
                shutil.copyfile(source, normalized)
            else:
                with ZipFile(normalized, "w", compression=ZIP_DEFLATED) as out:
                    for name, item in entries:
                        out.writestr(PREFIX + name, upstream.read(item))
                    out.comment = COMMIT.encode("ascii")
        verify_archive(normalized)
        normalized.replace(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Daha önce temin edilmiş özgün ya da commit ZIP'i")
    parser.add_argument("--out", type=Path, default=DESTINATION)
    args = parser.parse_args()
    if args.source is None and args.out.is_file():
        verify_archive(args.out)
    else:
        prepare(args.source, args.out)
    print(f"Stereo-Restore {COMMIT}: {args.out.resolve()}")
