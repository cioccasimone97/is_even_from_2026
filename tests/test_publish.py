import unittest
from unittest.mock import patch

import generator


class PublishTests(unittest.TestCase):
    def test_batches_and_push(self):
        width = generator.DEFAULT.width
        with patch.object(generator, "COMMIT_BATCH_SIZE", 2), patch.object(generator.subprocess, "run") as run:
            generator.publish([n * width for n in range(5)])
        calls = run.call_args_list
        self.assertEqual(len(calls), 7)
        for index, expected in enumerate((2, 2, 1)):
            add, commit = calls[index * 2:index * 2 + 2]
            self.assertEqual(add.args[0][:2], ["git", "add"])
            self.assertEqual(commit.args[0][:3], ["git", "commit", "--only"])
            self.assertEqual(add.kwargs["input"], commit.kwargs["input"])
            self.assertEqual(add.kwargs["input"].count(b"\0"), expected)
        self.assertEqual(calls[-1].args[0], ["git", "push"])

    def test_empty_does_nothing(self):
        with patch.object(generator.subprocess, "run") as run:
            generator.publish([])
        run.assert_not_called()
