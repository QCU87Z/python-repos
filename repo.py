import gzip
import os
import hashlib
import sys
import xml.etree.ElementTree as ET
import zstandard as zstd
from memory_profiler import profile

@profile
def decompress_gz(file: str) -> bytes:
    with gzip.open(file, 'rb') as f:
        file_content = f.read()
    return file_content

@profile
def decompress_zstd(file: str) -> bytes:
    dctx = zstd.ZstdDecompressor()
    with open(file, 'rb') as f:
        file_content = dctx.decompress(f.read(), max_output_size=268435456)  # 256MB limit
    return file_content

def check_package_checksum(file: str, expected_checksum: str) -> bool:
    try:
        sha256 = hashlib.sha256()
        with open(file, 'rb') as f:
            while chunk := f.read(8192):
                sha256.update(chunk)
        return sha256.hexdigest() == expected_checksum
    except FileNotFoundError as e:
        print(f"File not found {file}: {e}")
        return False

@profile
def process_metadata(base_path: str):
    with open(os.path.join(base_path, "repodata", "repomd.xml"), 'r', encoding='utf-8') as file:
        tree = ET.parse(file)
    root = tree.getroot()
    content = None
    for elem in root.iter("{http://linux.duke.edu/metadata/repo}data"):
        if elem.attrib['type'] == 'primary':
            primary_location = elem.find("{http://linux.duke.edu/metadata/repo}location"
                                        ).attrib['href']
            print(f"Primary location: {primary_location}")
            if primary_location.endswith(".gz"):
                content = decompress_gz(os.path.join(base_path, primary_location))
            elif primary_location.endswith(".zst"):
                content = decompress_zstd(os.path.join(base_path, primary_location))
            else:
                print("Unknown compression format")
                return
            break  # Stop after finding the primary location
    if content is None:
        print("Primary metadata not found or could not be decompressed.", file=sys.stderr)
        return
    primary_tree = ET.ElementTree(ET.fromstring(content))
    primary_root = primary_tree.getroot()
    namespace = {'ns': 'http://linux.duke.edu/metadata/common'}
    for package in primary_root.findall('ns:package', namespace):
        name = package.find('ns:name', namespace).text
        location = package.find('ns:location', namespace).attrib['href']
        checksum = package.find('ns:checksum', namespace).text
        # print(f"Package: {name}, Location: {location}, Checksum: {checksum}")
        if not check_package_checksum(os.path.join(base_path, location), checksum):
            print(f"Checksum mismatch for package: {name}: {location}",file=sys.stderr)

def main():
    process_metadata("./test-data/9/")
    process_metadata("./test-data/0/")
    process_metadata("./test-data/f/")

if __name__ == "__main__":
    main()
