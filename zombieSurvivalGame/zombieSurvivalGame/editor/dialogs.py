"""
editor/dialogs.py — Native file dialogs and metadata dialog.

Owns:
  • _ask_open_file, _ask_save_file, _ask_image_file  (native OS panels)
  • open_load_dialog   (open building JSON, with pygame fallback list)
  • open_meta_dialog   (building metadata editor, full pygame loop)
"""

import json
import os
import subprocess as _sp
import sys as _sys

import pygame

from editor.model import (
    _IS_MAC, _DIR,
    BUILDINGS_DIR, BUILDINGS_JSON,
    WIN_W, WIN_H, MENU_H, STATUS_H,
)


# ── AppleScript / tkinter dialog scripts ─────────────────────────────────────

_OPEN_DIALOG_SCRIPT = """\
import sys, os, subprocess, tkinter, tkinter.filedialog
try:
    subprocess.run(['osascript','-e',
        'tell application "System Events" to set frontmost of first process whose unix id is '+str(os.getpid())+' to true'],
        capture_output=True, timeout=2)
except Exception: pass
root = tkinter.Tk(); root.withdraw()
root.lift(); root.attributes('-topmost', True); root.focus_force()
p = tkinter.filedialog.askopenfilename(
    title=sys.argv[1],
    initialdir=sys.argv[2],
    filetypes=[('Building JSON', '*.json'), ('All files', '*.*')]
)
print(p or '')
root.destroy()
"""

_SAVE_DIALOG_SCRIPT = """\
import sys, os, subprocess, tkinter, tkinter.filedialog
try:
    subprocess.run(['osascript','-e',
        'tell application "System Events" to set frontmost of first process whose unix id is '+str(os.getpid())+' to true'],
        capture_output=True, timeout=2)
except Exception: pass
root = tkinter.Tk(); root.withdraw()
root.lift(); root.attributes('-topmost', True); root.focus_force()
p = tkinter.filedialog.asksaveasfilename(
    title=sys.argv[1],
    initialdir=sys.argv[2],
    initialfile=sys.argv[3],
    defaultextension='.json',
    filetypes=[('Building JSON', '*.json')]
)
print(p or '')
root.destroy()
"""


def _ask_open_file(title="Open file", initial_dir=None, filetypes="json"):
    """Show a native open-file dialog. Returns path string, 'CANCELLED', or None."""
    idir = initial_dir or _DIR
    if _IS_MAC:
        loc_clause = f' default location (POSIX file "{idir}")' if os.path.isdir(idir) else ''
        script = f'POSIX path of (choose file with prompt "{title}"{loc_clause})'
        try:
            r = _sp.run(['osascript', '-e', script],
                        capture_output=True, text=True, timeout=120)
            if r.returncode != 0:
                return 'CANCELLED'
            p = r.stdout.strip()
            return p if p else None
        except Exception:
            pass
    try:
        r = _sp.run(
            [_sys.executable, '-c', _OPEN_DIALOG_SCRIPT, title, idir],
            capture_output=True, text=True, timeout=120
        )
        p = r.stdout.strip()
        return p if p else None
    except Exception:
        pass
    return None


def _ask_save_file(title="Save file", default_name="building.json", initial_dir=None):
    """Show a native save-file dialog. Returns path or None."""
    idir = initial_dir or _DIR
    if _IS_MAC:
        loc_clause = f' default location (POSIX file "{idir}")' if os.path.isdir(idir) else ''
        script = (f'POSIX path of (choose file name with prompt "{title}"'
                  f' default name "{default_name}"{loc_clause})')
        try:
            r = _sp.run(['osascript', '-e', script],
                        capture_output=True, text=True, timeout=120)
            p = r.stdout.strip()
            if p and not p.endswith('.json'):
                p += '.json'
            return p if p else None
        except Exception:
            pass
    try:
        r = _sp.run(
            [_sys.executable, '-c', _SAVE_DIALOG_SCRIPT, title, idir, default_name],
            capture_output=True, text=True, timeout=120
        )
        p = r.stdout.strip()
        if p and not p.endswith('.json'):
            p += '.json'
        return p if p else None
    except Exception:
        pass
    return None


def _ask_image_file(title="Import image", initial_dir=None):
    """Show a native open-file dialog for images. Returns path or None."""
    idir = initial_dir or _DIR
    if _IS_MAC:
        loc_clause = f' default location (POSIX file "{idir}")' if os.path.isdir(idir) else ''
        script = f'POSIX path of (choose file with prompt "{title}"{loc_clause})'
        try:
            r = _sp.run(['osascript', '-e', script],
                        capture_output=True, text=True, timeout=120)
            if r.returncode != 0:
                return 'CANCELLED'
            p = r.stdout.strip()
            return p if p else None
        except Exception:
            pass
    _IMGDLG = """
import sys, tkinter, tkinter.filedialog
root = tkinter.Tk(); root.withdraw()
root.lift(); root.attributes('-topmost', True); root.focus_force()
p = tkinter.filedialog.askopenfilename(
    title=sys.argv[1], initialdir=sys.argv[2],
    filetypes=[('Images','*.png *.jpg *.jpeg *.bmp *.gif'),('All','*.*')])
print(p or ''); root.destroy()
"""
    try:
        r = _sp.run([_sys.executable, '-c', _IMGDLG, title, idir],
                    capture_output=True, text=True, timeout=120)
        p = r.stdout.strip()
        return p if p else None
    except Exception:
        pass
    return None


# ── Building open dialog ──────────────────────────────────────────────────────

def open_load_dialog(surf, font, font_sm, clock):
    """Open a building JSON file via native picker or fallback keyboard list."""
    initial = BUILDINGS_DIR if os.path.isdir(BUILDINGS_DIR) else _DIR
    chosen  = _ask_open_file(title="Open building file", initial_dir=initial)
    if chosen == 'CANCELLED':
        return None
    if chosen:
        try:
            with open(chosen, encoding='utf-8') as f:
                entry = json.load(f)
            return entry[0] if isinstance(entry, list) else entry
        except Exception:
            pass

    # ── Fallback: keyboard list (shown only when dialog couldn't launch) ──
    if os.path.isdir(BUILDINGS_DIR):
        files = sorted(f for f in os.listdir(BUILDINGS_DIR) if f.endswith('.json'))
        data  = []
        for fname in files:
            with open(os.path.join(BUILDINGS_DIR, fname), encoding='utf-8') as f:
                data.append(json.load(f))
    elif os.path.exists(BUILDINGS_JSON):
        with open(BUILDINGS_JSON, encoding='utf-8') as f:
            data = json.load(f)
    else:
        data = []
    if not data: return None

    selected = 0
    while True:
        surf.fill((18, 20, 30))
        surf.blit(font.render("Open  (↑↓ select, Enter confirm, Esc cancel)",
                              True, (180, 200, 160)), (20, 16))
        for i, e in enumerate(data):
            col = (240, 220, 80) if i == selected else (150, 160, 140)
            surf.blit(font_sm.render(f"  {e['id']}  —  {e['label']}", True, col),
                      (30, 60 + i * 26))
        pygame.display.flip()
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT: return None
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_UP:   selected = max(0, selected - 1)
                elif ev.key == pygame.K_DOWN: selected = min(len(data)-1, selected + 1)
                elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER): return data[selected]
                elif ev.key == pygame.K_ESCAPE: return None
        clock.tick(30)


# ── Metadata dialog ───────────────────────────────────────────────────────────

def open_meta_dialog(surf, font, font_sm, clock, meta):
    fields = [
        ('id',             str,  'ID'),
        ('label',          str,  'Label'),
        ('weight',         int,  'Weight (0=landmark)'),
        ('wall_thickness', int,  'Wall thickness (px)'),
        ('wall_color',     list, 'Wall color [R,G,B]'),
        ('floor_color',    list, 'Floor color [R,G,B]'),
        ('grid_color',     list, 'Grid color [R,G,B]'),
        ('landmark',       bool, 'Landmark (true/false)'),
    ]
    values = {k: (json.dumps(v) if isinstance(v, list) else str(v)) for k, v, _ in fields}
    active, error = 0, ''
    while True:
        surf.fill((20, 22, 32))
        surf.blit(font.render("Metadata  (Tab/↑↓=field  Enter=confirm  Esc=cancel)",
                              True, (180, 200, 160)), (20, 14))
        for i, (key, typ, hint) in enumerate(fields):
            y   = 60 + i * 50
            sel = (i == active)
            pygame.draw.rect(surf, (30,34,50) if sel else (24,26,38),
                             (20, y, WIN_W-40, 40), border_radius=4)
            if sel:
                pygame.draw.rect(surf, (80,100,140), (20,y,WIN_W-40,40), 1, border_radius=4)
            surf.blit(font_sm.render(f"  {hint}", True, (100,110,130)), (28, y+2))
            surf.blit(font.render(f"  {values[key]}", True,
                                  (220,230,160) if sel else (180,190,150)), (28, y+18))
        if error:
            surf.blit(font_sm.render(error, True, (220,80,80)), (20, WIN_H-60))
        pygame.display.flip()
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT: return meta
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    return meta
                elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    new_meta, ok = dict(meta), True
                    for key, typ, _ in fields:
                        raw = values[key].strip()
                        try:
                            if typ == str:   new_meta[key] = raw
                            elif typ == int: new_meta[key] = int(raw)
                            elif typ == bool: new_meta[key] = raw.lower() in ('true','1','yes')
                            elif typ == list:
                                parsed = json.loads(raw)
                                if not (isinstance(parsed, list) and len(parsed)==3):
                                    raise ValueError
                                new_meta[key] = parsed
                        except Exception:
                            error = f"Invalid: {key}"; ok = False; break
                    if ok: return new_meta
                elif ev.key in (pygame.K_TAB, pygame.K_DOWN):
                    active = (active+1) % len(fields)
                elif ev.key == pygame.K_UP:
                    active = (active-1) % len(fields)
                elif ev.key == pygame.K_BACKSPACE:
                    values[fields[active][0]] = values[fields[active][0]][:-1]
                else:
                    ch = ev.unicode
                    if ch and ch.isprintable():
                        values[fields[active][0]] += ch
        clock.tick(30)
