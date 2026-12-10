import argparse

from code2doc import __version__


def main():
    parser = argparse.ArgumentParser(prog="code2doc", description="Code to document pipeline")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.parse_args()
    parser.print_help()


if __name__ == "__main__":
    main()
