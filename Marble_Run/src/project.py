## Copyright 2026 Aaron Girard
## SPDX-License-Identifier: Apache-2.0
'''
Project paths, read from config/project.json.
'''
import json
import os

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_cfg(path=None):
    '''
    Load the project config.

    Args:
        path (str): config file, default config/project.json

    Returns:
        dict: the parsed config
    '''
    with open(path or os.path.join(root, 'config', 'project.json')) as f:
        return json.load(f)


def out_dirs(cfg=None):
    '''
    Absolute output folders from the config, created if missing.

    Returns:
        dict: folder key -> absolute path
    '''
    cfg  = cfg or load_cfg()
    dirs = {k: os.path.join(root, v) for k, v in cfg['dirs'].items()}
    for d in dirs.values():
        os.makedirs(d, exist_ok=True)
    return dirs


def piece_dir(name, cfg=None):
    '''
    Folder a piece's printable STL goes to, created if missing: its own folder
    when it is listed under "pieces" in the config, else the shared custom folder.

    Args:
        name (str): piece (STL) name
        cfg  (dict): project config

    Returns:
        str: absolute path
    '''
    cfg = cfg or load_cfg()
    own = cfg.get('pieces', {}).get(name)
    d   = os.path.join(root, own or cfg['dirs']['custom'])
    os.makedirs(d, exist_ok=True)
    return d


def prev_dir(name, cfg=None):
    '''
    Folder a piece's preview files go to, created if missing: the preview
    subfolder of its own folder, else the shared preview folder.

    Args:
        name (str): piece (STL) name
        cfg  (dict): project config

    Returns:
        str: absolute path
    '''
    cfg = cfg or load_cfg()
    own = cfg.get('pieces', {}).get(name)
    d   = os.path.join(root, own, 'preview') if own else os.path.join(root, cfg['dirs']['preview'])
    os.makedirs(d, exist_ok=True)
    return d


def stl_path(name, cfg=None):
    '''
    Path of a piece's printable STL.
    '''
    return os.path.join(piece_dir(name, cfg), name + '.stl')
