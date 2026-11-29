from wcr.domain import split_sentences


def main() -> None:
    text = "Revenue grew 12% this quarter. We may be unable to renew our largest contract."
    for s in split_sentences(text, min_chars=10):
        print("-", s)
