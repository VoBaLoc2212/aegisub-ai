"""Export subtitle timing independently of optional karaoke highlighting."""

from .ass import render


def effective_tag(karaoke, tag="kf"):
    if tag not in ("k", "kf", "off"):
        raise ValueError("Invalid karaoke tag")
    return tag if karaoke and tag != "off" else "off"


def render_ass(lines, *, karaoke=False, tag="kf"):
    if not isinstance(lines, list) or not lines:
        raise ValueError("No timed subtitle lines to export")
    return render(lines, effective_tag(karaoke, tag))


def variants(lines, *, karaoke=False, tag="kf"):
    """Base subtitles are always available; karaoke files are opt-in."""
    chosen = effective_tag(karaoke, tag)
    plain = render_ass(lines)
    files = {"subtitles.ass": plain, "lines.ass": plain}
    if chosen == "off":
        return files, {"karaoke_enabled": False, "karaoke_tag": None, "primary_artifact": "subtitles.ass"}
    for effect in ("k", "kf"):
        files[f"karaoke-{effect}.ass"] = render_ass(lines, karaoke=True, tag=effect)
    files["karaoke.ass"] = files[f"karaoke-{chosen}.ass"]
    return files, {"karaoke_enabled": True, "karaoke_tag": chosen, "primary_artifact": "karaoke.ass"}
