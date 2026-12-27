# Phase 128: pictures as input

Approach: Spec Kit (specs/034-pictures), Lane 1.

A picture dropped or pasted on a text box of Start a run is read by the model that reads images for the Chat
(`vision.read_picture`); its text goes into the box. `can_see` guesses from a model's id whether it can see pictures, only
to pick one by itself. Tested with stand-in models: how well a real one reads a receipt or handwriting isn't tried.
