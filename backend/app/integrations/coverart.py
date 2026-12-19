def front_cover_url(release_group_mbid: str, size: int = 500) -> str:
    """Cover Art Archive redirects to the image; the browser loads it directly."""
    return f"https://coverartarchive.org/release-group/{release_group_mbid}/front-{size}"
