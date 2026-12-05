"""Minimal entry point: spawned parser children must not import Qt on startup."""
if __name__ == '__main__':
    import multiprocessing
    multiprocessing.freeze_support()
    from explorer import main
    raise SystemExit(main())
