def filter_videogames(videogames, query="", genre="", platform=""):
    """Return the video games that satisfy every supplied criterion."""
    normalized_query = (query or "").strip().casefold()
    selected_genre = (genre or "").strip()
    selected_platform = (platform or "").strip()

    return [
        videogame
        for videogame in videogames
        if (
            not normalized_query
            or normalized_query in videogame["title"].casefold()
        )
        and (
            not selected_genre
            or selected_genre in videogame["genres"]
        )
        and (
            not selected_platform
            or selected_platform in videogame["platforms"]
        )
    ]
