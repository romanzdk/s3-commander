"""Moving a folder into itself must not delete the data."""

import sys
import types
import unittest
from pathlib import Path

sys.modules.setdefault("boto3", types.ModuleType("boto3"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from s3_browser import s3_client  # noqa: E402


class FakeS3:
    def __init__(self):
        self.objects = {"a/1.txt": b"1", "a/2.txt": b"2", "b/x": b"x"}

    def copy_object(self, CopySource, Bucket, Key):
        self.objects[Key] = self.objects[CopySource["Key"]]

    def delete_object(self, Bucket, Key):
        self.objects.pop(Key, None)

    def get_paginator(self, name):
        outer = self

        class Paginator:
            def paginate(self, Bucket, Prefix):
                keys = [key for key in list(outer.objects) if key.startswith(Prefix)]
                return [{"Contents": [{"Key": key} for key in keys]}]

        return Paginator()


class MoveOverlapTest(unittest.TestCase):
    def setUp(self):
        self.fake = FakeS3()
        s3_client._get_client_internal = lambda: self.fake

    def test_move_into_child_is_refused_and_keeps_files(self):
        with self.assertRaises(s3_client.PathOverlapError):
            s3_client.move_prefix("bk", "a/", "bk", "a/a/")
        self.assertEqual(sorted(self.fake.objects), ["a/1.txt", "a/2.txt", "b/x"])

    def test_move_onto_same_prefix_is_refused(self):
        with self.assertRaises(s3_client.PathOverlapError):
            s3_client.move_prefix("bk", "a/", "bk", "a/")
        self.assertIn("a/1.txt", self.fake.objects)

    def test_move_to_another_folder_keeps_a_copy_and_removes_the_source(self):
        s3_client.move_prefix("bk", "a/", "bk", "c/a/")
        self.assertEqual(
            sorted(self.fake.objects),
            ["b/x", "c/a/1.txt", "c/a/2.txt"],
        )
        self.assertEqual(self.fake.objects["c/a/1.txt"], b"1")

    def test_cross_bucket_move_does_not_delete_the_new_keys(self):
        s3_client.move_prefix("bk", "a/", "other", "a/a/")
        self.assertEqual(self.fake.objects["a/a/1.txt"], b"1")
        self.assertNotIn("a/1.txt", self.fake.objects)


if __name__ == "__main__":
    unittest.main()
