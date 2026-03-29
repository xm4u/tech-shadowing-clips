from app.services.youtube import is_youtube_url, parse_progress_line


def test_accepts_supported_youtube_hosts():
    assert is_youtube_url("https://www.youtube.com/watch?v=abc")
    assert is_youtube_url("https://youtu.be/abc")


def test_rejects_lookalike_and_non_http_urls():
    assert not is_youtube_url("https://youtube.com.example.com/watch?v=abc")
    assert not is_youtube_url("javascript://youtube.com/watch?v=abc")


def test_parses_machine_readable_ytdlp_progress():
    progress = parse_progress_line("__YTDLP_PROGRESS__|25|NA|100|12.5|6\n")

    assert progress == {
        "downloaded_bytes": 25,
        "total_bytes": 100,
        "speed": 12.5,
        "eta": 6.0,
    }
