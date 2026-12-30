"""Fetch only named members of the public CC BY 4.0 Zenodo archives.

Offsets, inflated sizes and CRCs come from the archives' ZIP central directories.
Unpack inside tmp, outside the tracked results and Docker build context.
"""
import argparse
from dataclasses import dataclass
from pathlib import Path
import re
import struct
from urllib.request import Request, urlopen
import zlib


@dataclass(frozen=True)
class Member:
    name: str
    record: int
    offset: int
    span: int
    compressed: int
    size: int
    crc: int
    filename: str

    @property
    def url(self):
        archive = "FOLDERS.zip" if self.record == 10412857 else "experimental_data.zip"
        return f"https://zenodo.org/api/records/{self.record}/files/{archive}/content"


MEMBERS = (
    Member("impulsive", 10412857, 173326437, 11486133, 5711465, 17672843, 1732320684,
           "Impulsive_Y_2022_01_19.xlsx"),
    Member("first", 10412857, 184812673, 209896463, 209896316, 210236374, 1031636396,
           "1_IMP_WO_Y_MVI_1977_MUTE.MOV"),
    Member("second", 10412857, 394709136, 211260417, 211260269, 211596407, 3755631977,
           "2_IMP_B10_Y_MVI_1978_MUTE.MOV"),
    Member("zhang-sensor", 21400638, 10291641705, 1444056, 1443985, 7157574, 2865178648,
           "sine005_20.txt"),
    Member("zhang-front", 21400638, 2133848440, 196410920, 196410839, 196410839, 2624137422,
           "sine005_20_front.mp4"),
)


def request_range(member, path):
    offset = path.stat().st_size if path.exists() else 0
    if offset == member.span:
        return
    start, stop = member.offset + offset, member.offset + member.span - 1
    request = Request(member.url, headers={"Range": f"bytes={start}-{stop}"})
    with urlopen(request, timeout=90) as response:
        header = response.headers.get("Content-Range", "")
        if response.status != 206 or not re.fullmatch(f"bytes {start}-{stop}/[0-9]+", header):
            raise IOError("Archive did not honor the requested byte interval.")
        with path.open("ab") as out:
            while data := response.read(1024*1024):
                out.write(data)
    if path.stat().st_size != member.span:
        raise IOError("Incomplete archive range. Rerun to resume.")


def unpack(member, path):
    target = path.parent / member.filename
    if target.exists() and target.stat().st_size == member.size:
        with target.open("rb") as out:
            crc = 0
            while data := out.read(1024*1024):
                crc = zlib.crc32(data, crc)
        if crc == member.crc:
            return target
    with path.open("rb") as stream:
        if member.name == "impulsive":
            # The range also contains the other direction's worksheet.
            stream.seek(179100970-member.offset)
        header = struct.unpack("<IHHHHHIIIHH", stream.read(30))
        if header[0] != 0x04034B50 or header[3] not in (0, 8):
            raise ValueError("Unexpected archive member.")
        if stream.read(header[-2]).decode().split("/")[-1] != member.filename:
            raise ValueError("Archive membership changed.")
        stream.read(header[-1])
        remaining = member.compressed
        decoder = zlib.decompressobj(-15)
        crc = 0
        temporary = target.with_suffix(".partial")
        with temporary.open("wb") as output:
            while remaining:
                data = stream.read(min(remaining, 1024*1024))
                if not data:
                    raise IOError("Truncated archive member.")
                remaining -= len(data)
                plain = decoder.decompress(data) if header[3] == 8 else data
                crc = zlib.crc32(plain, crc)
                output.write(plain)
        if crc != member.crc or temporary.stat().st_size != member.size:
            raise IOError(f"Bad size or CRC for {member.filename}")
        temporary.replace(target)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("members", nargs="*", help="Optional member names, default all.")
    parser.add_argument("--root", type=Path, default=Path("tmp/phase3-real"))
    args = parser.parse_args()
    args.root.mkdir(exist_ok=True, parents=True)
    for member in MEMBERS:
        if args.members and member.name not in args.members:
            continue
        path = args.root / (member.name + ".part")
        request_range(member, path)
        print(unpack(member, path), "verified", flush=True)


if __name__ == "__main__":
    main()
