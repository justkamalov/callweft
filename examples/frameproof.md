# A caption disappears for one frame

[Back to Callweft](../README.md) · [По-русски](frameproof.ru.md)

A white overlay briefly hides a caption. At normal playback speed it is easy to miss. Here are three consecutive frames from the test.

![The caption is visible in frames 16 and 18. A white box covers it in frame 17.](frameproof.png)

**[Frameproof](https://github.com/justkamalov/frameproof)** is our tool for checking portrait videos. You select an area that should stay the same. Frameproof compares it with the original on every frame. In this three-second clip it flagged **one frame out of 72**. Its index is 17, counting from zero.

How do we know a future update will still catch such a short glitch? Let's find the test and the function that compares frames.

## What Callweft found

We searched for `compare single frame obstruction` in the source of Frameproof 0.1.0.

```text
Indexed 3 | skipped candidates 0
test_frameproof.py:105  test_single_frame_obstruction  [line 13 imports frameproof.py]
frameproof.py:241  compare  [imported by test_frameproof.py:13]
```

1. Open `test_frameproof.py` at line 105. The test hides the caption on frame 17, then checks that exactly one frame was flagged and that its index is correct.
2. Open `frameproof.py` at line 241. The `compare` function compares the selected areas and finds the frame with the largest change.

Frameproof checks the video. Callweft helps you find these two pieces of code even if you have no video tools installed.

## Repeat the search

You need separate copies of both projects at version 0.1.0. The Callweft archive includes this walkthrough. Frameproof is distributed separately.

1. Extract the two archives. Put `callweft-0.1.0` and `frameproof-0.1.0` side by side. Make sure the first folder contains `callweft.py` and the second contains `frameproof.py`.
2. Open your terminal in the **parent folder** where you can see both projects. If you named the folders differently, use those names in the command.
3. Run the following line with Python 3.11 or newer.

```sh
python -I -B -S callweft-0.1.0/callweft.py frameproof-0.1.0 "compare single frame obstruction"
```

To run the video test itself, open a terminal in the Frameproof folder and follow its instructions to install FFmpeg. Then run this command.

```sh
python -B -S -m unittest -v test_frameproof.Workflows.test_single_frame_obstruction
```

Look for `OK` at the end. This means the test confirmed the obstruction was detected. The test cleans up its temporary files. To get clips you can watch, run `python -I -B -S frameproof.py demo demo` in the same folder. In that separate example the white overlay covers all 48 frames of the edit.
