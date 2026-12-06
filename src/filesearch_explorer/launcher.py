"""Application entry point shared by Python and PyInstaller."""

def main():
    import multiprocessing

    multiprocessing.freeze_support()
    from filesearch_explorer.explorer import main as run

    return run()


if __name__ == "__main__":
    raise SystemExit(main())
