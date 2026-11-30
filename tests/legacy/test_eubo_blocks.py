import unittest

from experiment.legacy.block_arms import EUBOBlocks
from tests.test_guess_blocks import GuessBlocksTest


class EUBOBlocksTest(GuessBlocksTest):  # the same session with EUBO pairs passes the same checks
    session = EUBOBlocks


del GuessBlocksTest  # run it only from tests/test_guess_blocks.py

if __name__ == '__main__':
    unittest.main()
