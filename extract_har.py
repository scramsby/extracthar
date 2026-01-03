import base64
from pathlib import Path
from urllib.parse import urlparse
import logging
from typing import Dict, List
import re

try:
    from haralyzer import HarParser
except ImportError:
    raise ImportError("haralyzer module is required. Install with: pip install haralyzer")

# Configure root logger (set level via command-line args in real apps)
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.DEBUG
)
logger = logging.getLogger(__name__)


def clean_filename(base_name: str) -> str:
    """Clean filename by removing invalid characters and normalizing whitespace."""
    safe_chars = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-")
    cleaned = []
    for char in base_name:
        if char in safe_chars:
            cleaned.append(char)
        else:
            cleaned.append('_')
    return ''.join(cleaned).strip()


def get_image_extension(mime_type: str) -> str:
    """Get file extension from MIME type."""
    mime_ext_map: Dict[str, str] = {
        'image/jpeg': '.jpg',
        'image/jpg': '.jpg',
        'image/png': '.png',
        'image/gif': '.gif',
        'image/webp': '.webp',
        'image/svg+xml': '.svg',
        'image/bmp': '.bmp',
        'image/apng': '.apng',
        'image/avif': '.avif'
    }
    
    for mime_prefix, ext in mime_ext_map.items():
        if mime_type.startswith(mime_prefix):
            return ext
    return ''


def get_image_filename(url: str, mime_type: str) -> str:
    """Generate safe filename from URL and MIME type."""
    parsed = urlparse(url)
    base_name = Path(parsed.path).name or 'image'
    
    clean_base = clean_filename(Path(base_name).stem)
    ext = get_image_extension(mime_type)
    
    # Check if stem matches pattern: ^\d+-[\da-fA-F]+$
    if re.match(r'^\d+-[\da-fA-F]+$', clean_base):
        clean_base = clean_base.split('-', 1)[0]  # Trim everything after first hyphen
    
    if not ext:
        return f"{clean_base}.bin"
    
    return f"{clean_base}{ext}"


def save_image_data(save_dir: Path, url: str, mime_type: str, content) -> bool:
    """Save image data as file with unique filename in specified directory."""
    try:
        if isinstance(content, str):
            try:
                data = base64.b64decode(content)
            except Exception as e:
                logger.warning(f"Failed to decode base64 for {url}: {str(e)}")
                return False
        else:
            data = content

        if not data or len(data) == 0:
            logger.warning(f"Empty image data for {url}")
            return False

        filename = get_image_filename(url, mime_type)
        full_path = save_dir / filename

        counter = 1
        while full_path.exists():
            stem, suffix = Path(filename).stem, Path(filename).suffix
            new_name = f"{stem}_{counter}{suffix}"
            full_path = save_dir / new_name
            counter += 1

        full_path.parent.mkdir(parents=True, exist_ok=True)
        with open(full_path, 'wb') as f:
            f.write(data)

        logger.debug(f"Saved image {filename} for {url}")
        return True

    except Exception as e:
        logger.error(f"Critical error saving {url}: {str(e)}", exc_info=True)
        return False


def process_har_file(har_path: Path) -> None:
    """Process single HAR file and extract images into domain-based subdirectories."""
    try:
        logger.info(f"Starting processing for {har_path}")

        parser = HarParser.from_file(str(har_path))
        output_base = Path.cwd() / har_path.stem
        output_base.mkdir(parents=True, exist_ok=True)

        image_count = 0

        # Process all entries across pages (haralyzer 2.0+ structure)
        for page in parser.pages:
            logger.debug(f"Processing page: {page.url}")

            for entry in page.entries:
                request = entry.request
                response = entry.response

                mime_type = response.mimeType.lower()

                if not mime_type.startswith('image/'):
                    logger.debug(
                        f"Skipping non-image MIME type: {mime_type} for {request.url}"
                    )
                    continue

                # Process image content from response
                text_content = response.text

                # Parse URL for domain and path components
                parsed_url = urlparse(request.url)
                host = parsed_url.netloc
                url_path = Path(parsed_url.path)

                current_dir = output_base / host
                for part in url_path.parts[1:-1]:
                    current_dir /= part

                if save_image_data(current_dir, request.url, mime_type, text_content):
                    image_count += 1

        logger.info(f"Successfully extracted {image_count} images from '{har_path}'")

    except Exception as e:
        logger.error(f"Critical failure processing HAR file: {str(e)}", exc_info=True)


def main(paths: List[str]) -> None:
    """Process all provided paths (files or directories)."""
    for path_str in paths:
        p = Path(path_str)
        
        if not p.exists():
            logger.warning(f"Path does not exist - {path_str}")
            continue
        
        # Process directory
        if p.is_dir():
            har_files = list(p.glob('*.har'))
            
            if not har_files:
                logger.info(f"No .har files found in directory: {path_str}")
            else:
                for har_file in har_files:
                    process_har_file(har_file)

        # Process single file
        elif p.suffix == '.har':
            process_har_file(p)

        else:
            logger.debug(f"Skipping non-HAR file: {path_str}")


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Extract images from HAR files')
    parser.add_argument('paths', nargs='+', 
                        help='Paths to HAR files or directories containing .har files')
    args = parser.parse_args()

    main(args.paths)
