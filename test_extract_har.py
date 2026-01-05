import json
import base64
import pytest
from pathlib import Path
from _pytest.logging import LogCaptureFixture
from extract_har import (
    clean_filename,
    get_image_extension,
    get_image_filename,
    save_image_data,
    process_har_file,
)


@pytest.mark.parametrize(
    "input_str, expected",
    [
        ("test.txt", "test.txt"),
        ("file@name!.png", "file_name_.png"),
        ("  hello world  ", "__hello_world__"),
        ("!!!test!!!", "___test___"),
        ("_example_", "_example_"),
        ("  leading and trailing spaces   ", "__leading_and_trailing_spaces___"),
    ],
)
def test_clean_filename(input_str: str, expected: str) -> None:
    assert clean_filename(input_str) == expected


@pytest.mark.parametrize(
    "mime_type, expected_ext",
    [
        ("image/jpeg", ".jpg"),
        ("image/jpg", ".jpg"),
        ("image/png", ".png"),
        ("image/gif", ".gif"),
        ("image/webp", ".webp"),
        ("image/svg+xml", ".svg"),
        ("image/apng", ".apng"),
        ("image/avif", ".avif"),
        ("text/plain", ""),
        ("application/octet-stream", ""),
    ],
)
def test_get_image_extension(mime_type: str, expected_ext: str) -> None:
    assert get_image_extension(mime_type) == expected_ext


@pytest.mark.parametrize(
    "url, mime_type, expected_name",
    [
        ("https://example.com/image.jpg", "image/jpeg", "image.jpg"),
        ("https://example.com/456-abcdef.png", "image/png", "456.png"),
        ("https://example.com/file@name!.png", "image/png", "file_name_.png"),
        ("https://example.com/", "image/gif", "image.gif"),
        ("https://example.com/0a-1234abcd.png", "image/png", "0a-1234abcd.png"),
    ],
)
def test_get_image_filename(url: str, mime_type: str, expected_name: str) -> None:
    assert get_image_filename(url, mime_type) == expected_name


def test_save_image_data_valid_content(tmp_path: Path) -> None:
    save_dir = tmp_path / "test"
    url = "https://example.com/test.jpg"
    mime_type = "image/jpeg"
    content = base64.b64encode(b"test data").decode()

    result = save_image_data(save_dir, url, mime_type, content)
    assert result is True
    file_path = save_dir / "test.jpg"
    assert file_path.exists()
    with open(file_path, "rb") as f:
        assert f.read() == b"test data"


def test_save_image_data_bytes_content(tmp_path: Path) -> None:
    save_dir = tmp_path / "test"
    url = "https://example.com/test.png"
    mime_type = "image/png"
    content = b"binary data"

    result = save_image_data(save_dir, url, mime_type, content)
    assert result is True
    file_path = save_dir / "test.png"
    assert file_path.exists()
    with open(file_path, "rb") as f:
        assert f.read() == b"binary data"


def test_save_image_data_empty_content(tmp_path: Path) -> None:
    save_dir = tmp_path / "test"
    url = "https://example.com/empty.jpg"
    mime_type = "image/jpeg"
    content = ""

    result = save_image_data(save_dir, url, mime_type, content)
    assert result is False


def test_save_image_data_invalid_base64(
    tmp_path: Path, caplog: LogCaptureFixture
) -> None:
    save_dir = tmp_path / "test"
    url = "https://example.com/invalid.jpg"
    mime_type = "image/jpeg"
    content = "!!! invalid base64 !!!"

    result = save_image_data(save_dir, url, mime_type, content)
    assert result is False
    assert "Failed to decode base64" in caplog.text


def test_save_image_data_file_collision(tmp_path: Path) -> None:
    save_dir = tmp_path / "test"
    save_dir.mkdir(parents=True, exist_ok=True)

    # First file creation
    url = "https://example.com/image.jpg"
    mime_type = "image/jpeg"
    content = base64.b64encode(b"first data").decode()
    assert save_image_data(save_dir, url, mime_type, content) is True

    # Second file creation (should rename)
    assert save_image_data(save_dir, url, mime_type, content) is True
    assert (save_dir / "image.jpg").exists()
    assert (save_dir / "image_1.jpg").exists()


def test_process_har_file(tmp_path: Path) -> None:
    # Create sample HAR content with image data
    har_content = {
        "log": {
            "version": "1.2",
            "pages": [
                {
                    "id": "page_1",
                    "title": "https://example.com",
                    "startedDateTime": "2026-01-05T03:09:57.263Z",
                    "pageTimings": {
                        "onContentLoad": 982.477999990806,
                        "onLoad": 1400.3060000250116,
                    },
                },
            ],
            "entries": [
                {
                    "pageref": "page_1",
                    "request": {"url": "https://example.com/image.jpg"},
                    "response": {
                        "content": {
                            "mimeType": "image/jpeg",
                            "text": base64.b64encode(b"real image data").decode(),
                        },
                    },
                },
                {
                    "pageref": "page_1",
                    "request": {"url": "https://test.com/logo.png"},
                    "response": {
                        "content": {
                            "mimeType": "image/png",
                            "text": base64.b64encode(b"logo data").decode(),
                        },
                    },
                },
                {
                    "pageref": "page_1",
                    "request": {"url": "https://example.com/456-abcdef.svg"},
                    "response": {
                        "content": {
                            "mimeType": "image/svg+xml",
                            "text": base64.b64encode(b"<svg>data</svg>").decode(),
                        },
                    },
                },
                {
                    "pageref": "page_1",
                    "request": {"url": "https://example.com/other.txt"},
                    "response": {
                        "content": {
                            "mimeType": "text/plain",
                            "text": "not an image",
                        },
                    },
                },
            ],
        }
    }

    har_path = tmp_path / "test.har"
    with open(har_path, "w") as f:
        json.dump(har_content, f)

    process_har_file(har_path)

    # Check output structure
    output_dir = tmp_path / "test"  # stem of test.har is "test"

    # Example.com domain directory
    example_dir = output_dir / "example.com"
    assert example_dir.exists()
    assert (example_dir / "image.jpg").exists()
    assert (example_dir / "456.svg").exists()  # Pattern: 456-abcdef -> trimmed to 456

    # Test.com domain directory
    test_dir = output_dir / "test.com"
    assert test_dir.exists()
    assert (test_dir / "logo.png").exists()

    # Verify image content
    with open(example_dir / "image.jpg", "rb") as f:
        assert f.read() == b"real image data"

    with open(test_dir / "logo.png", "rb") as f:
        assert f.read() == b"logo data"


def test_process_har_file_non_image(tmp_path: Path, caplog: LogCaptureFixture) -> None:
    # HAR file with no images
    har_content = {
        "log": {
            "version": "1.2",
            "pages": [
                {
                    "id": "page_1",
                    "title": "https://example.com",
                    "startedDateTime": "2026-01-05T03:09:57.263Z",
                    "pageTimings": {
                        "onContentLoad": 982.477999990806,
                        "onLoad": 1400.3060000250116,
                    },
                },
            ],
            "entries": [
                {
                    "pageref": "page_1",
                    "request": {"url": "https://example.com/text.txt"},
                    "response": {
                        "content": {
                            "mimeType": "text/plain",
                            "text": "data",
                        },
                    },
                }
            ],
        }
    }

    har_path = tmp_path / "test.har"
    with open(har_path, "w") as f:
        json.dump(har_content, f)

    process_har_file(har_path)
    assert "Skipping non-image MIME type" in caplog.text
