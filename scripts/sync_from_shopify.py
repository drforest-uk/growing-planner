#!/usr/bin/env python3
"""Sync the Growing Planner from the live Dr Forest Shopify store into this repository.

Reads the public page at drforest.co.uk/pages/growing-planner and copies:
  - the planner script (growing-planner-v*.js) from Shopify's CDN
  - the crop picture sprite the script loads
  - the page body (intro, planner mount, guide and FAQ)
  - the page CSS rendered from the theme snippet

When the script's version changes, every reference to the old filename is updated
and the new version is written to $GITHUB_OUTPUT so the workflow can tag a release.
Uses only the Python standard library.
"""
import datetime, glob, hashlib, os, re, sys, urllib.request

PAGE = "https://www.drforest.co.uk/pages/growing-planner"
UA = "Mozilla/5.0 (compatible; drforest-uk growing-planner sync; +https://github.com/drforest-uk/growing-planner)"
TEXT_FILES = ["README.md", "index.html", "example.html", "CONTRIBUTING.md", "SECURITY.md"]


def get(url, accept="*/*"):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def write_if_changed(path, data):
    old = open(path, "rb").read() if os.path.exists(path) else None
    if old == data:
        return False
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    open(path, "wb").write(data)
    print(f"updated {path} ({len(data):,} bytes)")
    return True


def replace_everywhere(old, new):
    for f in TEXT_FILES:
        if os.path.exists(f):
            s = open(f, encoding="utf-8").read()
            if old in s:
                open(f, "w", encoding="utf-8").write(s.replace(old, new))
                print(f"renamed {old} -> {new} in {f}")


def output(key, value):
    print(f"{key}={value}")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as fh:
            fh.write(f"{key}={value}\n")


def main():
    html = get(PAGE, "text/html").decode("utf-8", "replace")

    # 1. The planner script
    m = re.search(r'src="(https://cdn\.shopify\.com/[^"]*?/(growing-planner-v[0-9a-z.-]+\.js)[^"]*)"', html)
    if not m:
        sys.exit("Could not find the planner script on the live page; nothing changed.")
    js_url, js_name = m.group(1).replace("&amp;", "&"), m.group(2)
    js = get(js_url, "application/javascript")
    if len(js) < 100_000 or b"gp-root" not in js:
        sys.exit("Downloaded script does not look like the planner; nothing changed.")
    version = re.search(r"growing-planner-(v[0-9a-z.-]+)\.js", js_name).group(1)

    old_js = [p for p in glob.glob("growing-planner-v*.js") if p != js_name]
    write_if_changed(js_name, js)
    for p in old_js:
        os.remove(p)
        replace_everywhere(p, js_name)
        print(f"removed old script {p}")
    previous = re.search(r"growing-planner-(v[0-9a-z.-]+)\.js", old_js[0]).group(1) if old_js else version

    # 2. The crop sprite, kept beside the script
    s = re.search(rb'"(growing-planner-sprite-[0-9a-f]+\.webp)"', js)
    if s:
        sprite = s.group(1).decode()
        base = js_url.split("?")[0].rsplit("/", 1)[0]
        write_if_changed(sprite, get(f"{base}/{sprite}", "image/webp,*/*"))
        for p in glob.glob("growing-planner-sprite-*.webp"):
            if p != sprite:
                os.remove(p)
                replace_everywhere(p, sprite)
                print(f"removed old sprite {p}")

    # 3. The page body: from the intro header to the "more tools" line
    a = html.find('<header class="gp-intro"')
    b = html.find('<p class="gp-more-tools"', a)
    if a != -1 and b != -1:
        b = html.find("</p>", b) + 4
        write_if_changed("shopify-page/growing-planner-body.html", (html[a:b].strip() + "\n").encode())

    # 4. The page CSS rendered from the theme snippet
    c = re.search(r'<style id="drf-gp-page-css">.*?</style>', html, re.S)
    if c:
        body = ("{%- comment -%}\n  Growing Planner page CSS. Rendered from sections/df-page-clean.liquid "
                "when page.handle is growing-planner.\n  Synced from the live page.\n{%- endcomment -%}\n"
                + c.group(0).strip() + "\n")
        write_if_changed("theme/snippets/drf-growing-planner-css.liquid", body.encode())

    # 5. Changelog entry for a new version
    if version != previous and os.path.exists("CHANGELOG.md"):
        log = open("CHANGELOG.md", encoding="utf-8").read()
        if f"## {version} " not in log:
            today = datetime.date.today().strftime("%-d %B %Y")
            entry = f"## {version} — {today}\n\nSynced from the live planner on drforest.co.uk (previously {previous}).\n\n"
            log = log.replace("# Changelog\n\n", "# Changelog\n\n" + entry, 1)
            open("CHANGELOG.md", "w", encoding="utf-8").write(log)

    output("version", version)
    output("new_version", "true" if version != previous else "false")
    output("sha256", hashlib.sha256(js).hexdigest()[:12])


if __name__ == "__main__":
    main()
