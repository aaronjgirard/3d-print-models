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
    Load the project config. Plates of pieces that live outside this project can be given in a file of
    their own, a JSON object of plates named by the environment variable MARBLE_RUN_PLATES: they are added
    to "plates".

    Args:
        path (str): config file, default config/project.json

    Returns:
        dict: the parsed config
    '''
    with open(path or os.path.join(root, 'config', 'project.json')) as f:
        cfg = json.load(f)
    more = os.environ.get('MARBLE_RUN_PLATES')
    if more:
        with open(more) as f:
            cfg.setdefault('plates', {}).update(json.load(f))
    return cfg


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


def piece_rel(name, cfg=None):
    '''
    Folder of a piece relative to the project root: the folder listed for it
    under "pieces" in the config, else a folder of its own name in the pieces
    folder ("pieces" under "dirs").

    Args:
        name (str): piece (STL) name
        cfg  (dict): project config

    Returns:
        str: relative path
    '''
    cfg = cfg or load_cfg()
    own = None if name.startswith('_') else cfg.get('pieces', {}).get(name)
    return own or os.path.join(cfg.get('dirs', {}).get('pieces', ''), name)


def piece_dir(name, cfg=None):
    '''
    Folder a piece's printable STL goes to, created if missing: the folder
    listed for it under "pieces" in the config, else a folder of its own name
    in the pieces folder.

    Args:
        name (str): piece (STL) name
        cfg  (dict): project config

    Returns:
        str: absolute path
    '''
    d = os.path.join(root, piece_rel(name, cfg))
    os.makedirs(d, exist_ok=True)
    return d


def prev_dir(name, cfg=None):
    '''
    Folder a piece's preview files go to, created if missing: the preview
    subfolder of its piece folder.

    Args:
        name (str): piece (STL) name
        cfg  (dict): project config

    Returns:
        str: absolute path
    '''
    d = os.path.join(root, piece_rel(name, cfg), 'preview')
    os.makedirs(d, exist_ok=True)
    return d


def stl_path(name, cfg=None):
    '''
    Path of a piece's printable STL (the folder is not created).
    '''
    return os.path.join(root, piece_rel(name, cfg), name + '.stl')
