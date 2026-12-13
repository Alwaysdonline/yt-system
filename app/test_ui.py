from ytsys import ui

t = ui.layout("Test", "<p>x</p>", "/ai").body.decode()
for url, name in ui.NAV:
    assert url in ui.ICONS, "missing icon for " + url
    assert 'aria-label="%s"' % name in t and ">%s<" % name in t, name
print("1 ok: every page has an icon, a label and an accessible name")
assert t.count('class="on"') == 1 and 'aria-current="page"' in t
print("2 ok: exactly one page is marked as current")
assert 'id="menubtn"' in t and 'id="railbtn"' in t and 'id="scrim"' in t
assert t.count('class="ico"') >= len(ui.NAV) + 3
print("3 ok: both 3-line buttons, the scrim and the icons are present")
assert "touchstart" in t and "touchend" in t and 'data-nav' in t
print("4 ok: swipe handlers and the strip setting are present")
assert ">Menu<" not in t
print("5 ok: the old text Menu button is gone")
print("ALL UI CHECKS PASSED")
