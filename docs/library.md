# Library and Auto crop, in detail

## While a scan is running

Scanned pictures can stay open during a scan: a picture shows up in its roll a few seconds after it
is saved, and the folder list on the left follows (counts, a new roll). Nothing has to be reloaded.
The page asks the app every two seconds whether anything was saved and loads its lists again only
then. It holds off while you crop, pick the film base, have a window open or type in a field, and
catches up when you are done. Ticks, filters and the picture on show stay as they are.

## The order of the rolls

The list on the left starts with the roll scanned last. The Sort box over it changes that: Newest
first, Oldest first, Roll number (Roll 001 up, then other folders by name) or Name. The choice is
remembered. Newest and oldest go by the day a roll was last scanned, read from the scan date in its
file names (a file's own time changes whenever tags or dates are written into it); a folder whose
names carry no date goes by the time of its files. Rolls scanned on the same day go by their
number. Loose pictures stay on top. With nothing else asked for, the page opens the roll scanned
last (or the one being scanned into).

## Library: crop and turn without changing the files

In the Library (http://127.0.0.1:8765/library), crop and turn work like Lightroom: **the picture
files are never changed**. The crop and turn are kept as settings in the folder's `Library.json`,
so they are still there after you quit and open the app again, and the Library shows each picture
with them (grid, viewer and the strip of thumbnails along the bottom of the viewer).

- The buttons are on a bar under the picture: **⟲ Left / Right ⟳**, **Auto crop** (key A: finds
  the picture inside the frame, leaving out the film's edges, holder and gap, the same way as on
  the scanning screen), **Crop…** (key C: drag, then **Done**; the whole picture is shown while you
  crop, so a crop can be made larger again; **No crop** takes it off), **Show original** (key O)
  to compare with the file as it is, **Reset** to take the crop and turn off, and **Export…**.
- **Export…** (ticked pictures, or the picture on show) opens the Export dialog; see
  [Exporting](#exporting) below. **Export with previous** repeats the last export without it.
- Ticked pictures: **Auto crop** sets a crop on each one where it finds a border; **Reset crop &
  turn** takes them off.
- A RAW file is not cropped here. To make a picture again from its RAW file, use the Re-develop page.
- Copies made before 2026-11-25 (when crop and turn made new files straight away) stay in
  `Edited/` and are listed as versions of their picture.

## Exporting

**Export…** makes copies for use elsewhere. Every copy has the crop, turn, the roll's colour and
the date taken put in; the pictures themselves are never changed. The dialog is laid out like
Lightroom's: presets down the left, sections that fold on the right.

- **Presets**: *For Lightroom* (TIFF 16-bit, as scanned, all metadata, then opened in Lightroom),
  *Full size TIFF*, *JPEG to share*, *Small JPEG for email* are built in; they set the file, size
  and metadata and leave the folder and names alone. **Add** keeps everything in the dialog under
  a name of your own; **Update** and **Remove** change or delete yours. The dialog opens with what
  was used last. Presets are kept in `~/.coolscan-export.json`.
- **What to Export**: the ticked pictures, the whole roll (also the **Export roll…** button above
  the pictures) or all rolls; the finished pictures, their RAW scans (Archive mode's untouched
  scans, infrared channel kept in TIFF 16-bit) or both; with or without your crop and turn (RAW
  scans are then framed like their pictures); with or without the roll's colour of negatives.
  RAW scans go into a `RAW` folder in each roll's folder, or get `_RAW` in the name.
- **Export Location**: a chosen folder (optionally a subfolder; roll folders kept or everything in
  one folder) or each roll's `Edited/` folder (TIFF 16-bit only; those copies show in the app).
  A file already there: new name `(2)`, skip, or replace. Among the scans themselves names get
  `_modified` and nothing is ever replaced.
- **File Naming**: original name, custom name and number, date taken and number, roll and frame,
  or a template of `{name} {text} {seq} {date} {roll} {frame}`. The example shows the first name.
- **File Settings**: TIFF 16-bit (the default), TIFF 8-bit, PNG (8-bit), JPEG, HEIC or DNG, and
  the colour space (as scanned, sRGB, Adobe RGB, ProPhoto RGB). JPEG and HEIC are made by the Mac's
  own converter (`sips`) with the chosen quality. DNG is a linear DNG of the finished picture with
  its colour matrix and a straight tone curve; it is not the scanner's unprocessed data.
- **Image Sizing**: full size, or long edge / width and height / megapixels / percentage; never
  larger unless "Don't enlarge" is unticked. Resolution (pixels per inch) as scanned or typed.
- **Metadata**: everything (date, caption, tags, people, stars, scanner, film), all except people,
  date and caption only, or none; optional creator and copyright.
- **After Export**: nothing, Show in Finder, or Open in Lightroom.

The export runs in the background with a progress bar; **Stop** ends it after the picture in hand.
Code: `coolscan_app/exporting.py`, `web/export.js`; checks `checks/scripts/export_test.py` and
`checks/page/page_export.js`. Not yet tried on a Mac at the time of writing: JPEG and HEIC through
`sips`, and how Lightroom shows the DNG.

## Film correction (the colour of negatives), kept with each roll

**How to use it**

1. Open a picture of the roll and press **Film base** (key B). The frame is shown as it was
   scanned, as a negative.
2. Click on clear film: the strip between two pictures or along the film edge, the lightest orange
   or yellow part. Not the black holder and not the picture. A dashed blue circle ("clear film?")
   marks where the app thinks clear film is, with two answers: **Use** takes a sample there,
   **Not film** takes the circle away and it is not suggested there again. Or click anywhere else
   yourself. Nothing is used until you say so.
3. For a whole roll take a few samples: two or three clicks, then another picture or two the same
   way. The film base is the average of all the roll's samples (green circles; up to 60, kept as
   `"samples"` in `FilmProfile.json`). A sample that is another colour than the rest gets a warning.
   Film base stays on from picture to picture (arrows, the strip of pictures) until it is pressed
   again or Esc.
   The red × on a green circle takes that one sample away (the roll's last one stays: use Start
   again for that); **Start again** forgets them all.
4. Choose **This picture** to try it on that picture only, or **Whole roll** to put it on every
   picture of the roll. **Not now** keeps the film base with the roll without using it.

**Burnt-out clear film.** On a frame the scanner exposed long (a dense negative), the clear film
can come out pure white in the scan. Its colour cannot be measured there: what comes out is only
the scanner's exposure, a different number on every frame. A click on such a spot is refused and
says so; take the sample on another picture. (Until 2026-11-27 such clicks were kept, which gave
Roll 016 a base that was too dense and a blue cast; and only the last 12 samples were kept, which
dropped good ones. Samples found to be burnt out are set aside as `"samples_burnt"` in
`FilmProfile.json` and not used.)

**Two ways to use the film base** (the list in the **Film correction, whole roll** row;
`"balance"` in `FilmProfile.json`):

- **Film base alone** (`plain`, what a first pick gets): each colour runs in a straight line from
  the film base (black) to the brightest the roll's frames reach in that colour (white). It takes
  the film's orange colour off and does not balance the pictures against each other. For ordinary
  film (Kodak, Fuji, Agfa). (Until 92660de the three colours were given the same range instead;
  that turned whites cream on Roll 015.)
- **Film base, evened out over the roll** (`roll`; rolls picked before 2026-11-27 are this): on
  top of the base, the colours are balanced over all the roll's frames (the colour curve below).
  For old or faded film whose colour layers have drifted apart (Orwocolor, Svema). It assumes the
  roll as a whole has no colour of its own, so a roll that is mostly one colour comes out with the
  opposite cast: Roll 015 (Kodak Gold, Christmas, red curtains and carpet) turned green with it.
  With the base alone its whites measure neutral on four frames (1, 4, 12, 16); snow at night
  still leans pink.

**With and without, side by side.** On a picture that has film correction on, **Compare** (top
right, key V) lists **Without film correction** first: the same picture, cropped and turned the
same way, as it was saved (view `nofilm`).

**Where a picture's colour comes from** is written beside the open picture, next to the Film
correction button: "Colour: roll's film base", "roll's film base, evened out", "evened out over the
roll" or "this frame alone" (correction off for it, or none on the roll).

How the clear film is found for the dashed circle (`filmfix.clear_film`): the frame as scanned is
cut into small blocks; even blocks that are not burnt out are kept, and of those the thinnest;
touching blocks make a patch, patches at the frame's rim come first, then the bigger ones. It is a
fixed rule, not something learned from your picks, and it only ever suggests. A circle is shown
only for a patch at the rim that is big enough to be a gap or the film's edge and, once the roll has
samples, about their colour. A frame scanned tight to its picture has no clear film in it, and gets
no circle (tried on Rolls 009, 011, 012, 013, 015 and 016 on 2026-11-27). No circle is shown
within 0.08 of the frame of a sample already taken on that picture, or of a spot answered **Not
film**. The answers are kept in the roll's `ClearFilm.json` (`not_film` and `used`, each with the
picture, the spot and the film density measured there), so the finder can be taught from them
later; nothing learns from them yet.

Pictures with the correction on show **🎞 film corrected** under them. **Film correction** beside an
open picture switches it off or on for that picture; for several at once tick them and use
**Film correction: On / Off** in the row of actions. The **Film correction, whole roll** row under
the roll's description says how many pictures have it, has **Use on whole roll**, and *Off* in its
list takes it off the whole roll (the film base stays kept). The same short explanation is on the
page itself, under "How to use film correction".

Scanning never corrects from the film by itself: each frame is developed on its own, and its film
is measured and kept with the roll (`FilmColour.json`) without anyone asking. The correction is
put on here, where it can be taken off again.

Each roll folder can have a `FilmProfile.json` that says what its colour negatives are corrected
from (`"scope": "pictures"` in it means only the pictures it was switched on for, which
`Library.json` marks with `"colour": "roll"`).

A film's three colour layers do not gain density at the same rate, and in old film (Orwocolor,
Svema) they have drifted far apart, most of all in the thin parts: two numbers per colour then
leave thin, underexposed frames with a strong cast. So with "This roll's own frames" and "Film base
picked" the roll also gets a **colour curve**: the roll's frames together say how red, green and blue
run against each other from the clearest to the densest film (each frame's measurement in
`FilmColour.json` keeps how much film there is at each density, `q`). A roll scanned before the app
kept that has its RAW files looked at once, the first time it is shown. The curve assumes the roll
as a whole has no colour of its own (a roll of nothing but grass would come out less green).

- **Off (pictures as saved)** (no file): each frame's colour is the one it was scanned with,
  worked out from that frame alone.
- **This roll's own frames**: from the frames of this roll measured so far (needs 3 or more;
  frames are measured when they are scanned as colour negatives). It follows as more are scanned.
- **Film profile: …**: a saved film profile. Its numbers are copied into the roll's file, so the
  roll keeps them even if the profile is deleted later.
- **Film base picked**: for a film with an unusual mask (Orwocolor, Svema colour, expired film).
  Picked as in the steps above. The base sets where each
  colour starts; how far each colour goes still comes from the roll's measured frames (or that
  frame, if fewer than 3 are measured). A spot that is as dense as the picture is refused, and an
  uneven spot or one denser than parts of the picture gets a warning.

In the Library this works like crop and turn: **the picture files are never changed**. Pictures
that have a RAW file (Archive mode) are shown, and exported, with the roll's colour; **Show
original** shows them as saved. The app matches each saved picture with its RAW file colour by
colour (it also finds whether the flat or the Nikon Scan tone was used) and puts the roll's colour
in place of the frame's own. A picture made with colour restoration or grain reduction does not
match its RAW file closely enough and is shown as saved; the picture's info panel says why. Pictures
without a RAW file, RAW files themselves and other versions (Re-developed, Edited) are shown as they
are. Tones the saved picture had already cut off at pure black or white cannot come back; to get
them, develop the RAW file again on the Re-develop page.

**One picture off or on.** In the viewer, **Film correction** switches the roll's correction off
or on for that picture (ticked pictures: the **Film correction** row). It is kept in `Library.json`
(`"colour": "own"` or `"roll"`); the file is not changed.

**Another film scanned into the roll by mistake.** Every colour negative scanned is compared with
the roll's frames from earlier strips (once the roll has 3 or more): the colour of the film base,
that is how much denser the thinnest film is in green and blue than in red. When a strip's lies
clearly outside what the roll's frames already show (by more than 0.20 in density on its first
frame, 0.12 from the second on), an orange
bar appears above the frames and the log says so. Until you answer, that strip's frames are
coloured each on their own (never with the roll's colour) and kept out of the roll's measurements
(marked `"own"` in `FilmColour.json`, which the Library follows). The bar offers **New roll…**
(frames already scanned from the strip stay where they are), **Same film** (the marks come off, the
roll's colour is used again, and the Library shows the frames already scanned with it) and **Keep
in this roll, own colour**. A frame scanned with "Scan only the cropped part" is not measured, so
it is not compared. Until 2026-11-27 a strip was compared with the middle of the roll, which called the same film another one when frames had no clear film in them (the thinnest film is then a dark shadow, with the picture's colour): Roll 016, strip from frame 019.

## A crop kept to a shape

The **Shape** box next to Crop (scanning screen and Scanned pictures, the same shapes on both) has
Free, Same as the frame, 3:2, 4:3, 5:4, Square and 16:9.

- **Picking a shape** makes the crop in that shape at once: Auto crop finds the picture inside the
  frame as it always does, and the crop is the largest box of the shape that fits inside it, in the
  middle, the way round the picture is (wide on a wide picture). Dragging keeps the shape.
- **Each shape learns on its own.** When you move or resize the box of a shape and keep it, three
  things are remembered for that shape: how large you made it next to the largest that fits, where
  its middle sits in the picture, and whether you turned it the other way (tall on a wide picture).
  From your second crop of a shape on, the next crop of that shape starts there. The newest 12 crops
  of a shape decide, so a change of mind shows soon. Wide and tall pictures are kept apart when
  there are enough crops of each. A box kept exactly as Auto crop made it teaches nothing.
- **What it does not do.** A crop of a shape cuts into the picture on purpose, so it is never used to
  learn where the picture's edges are (the learning below); a free crop still is. A picture's crop
  remembers its shape in `Library.json` (`"shape"` beside `"crop"`).
- **Default crop shape** (Settings, Crop) is the shape the Shape box starts with. "Crop each frame
  automatically" and Auto crop on ticked pictures use it. Under it, Settings says what is known of
  each shape.
- Only numbers are kept (`shapes.json` in `~/.coolscan-crops`), no pictures. "Auto crop learns from
  my crops" switched off stops remembering; **Reset to default** forgets the shapes too.
- Check: `checks/scripts/cropshape_test.py`, `checks/page/page_crop_shape.js`. Tested with the
  pretend scanner and made-up pictures only.

## Auto crop that learns from your crops

Auto crop starts with a built-in rule (straight edges, dark or clear bands at the sides). It also
learns how **you** crop, and once that is closer to your crops than the rule, Auto crop crops your way.

- **What it learns from**: every crop you draw by hand on the scanning screen (whether or not "Crop
  each frame automatically" is on) and every crop kept in the Library. Clearing a crop teaches nothing.
- **When**: by itself after every 10 new crops, in the background, or now with **Learn from my
  crops** (Settings, Crop tab, and the Library's Crop row for ticked pictures).
- **What it knows about each frame**: the pixels along each side, where the built-in rule would
  cut, the film type (colour negative, slide, B&W, chromogenic B&W), whether it is the raw scan or
  the finished picture, and whether it has no colour (measured, so B&W is recognised even when
  the film type is unknown). So it can learn, say, a tighter crop on B&W.
- **One model**: a small neural network on numbers measured along each side, learned on the
  processor in seconds and tried on crops it was not trained on (5 rounds). It is not used until
  it beats the built-in rule. (Until 26 November 2026 a simple weighted model and a picture
  network (CNN) were learned beside it; they were taken out to keep learning light: on 11 rolls
  the small network's edges were within 1% of the hand crop 94.9% of the time, the CNN's 95.7%.)
- **Where it is kept**: what it **learned** is in the app's folder, in `models/`:
  `crop_model.json` (numbers only: the model's weights, how near it got to your crops, when it
  learned and how long it took; no pictures, no file names, no crops). It goes to GitHub with the app, so
  a new copy of the app starts with what was learned. What it **learns from** stays outside the app's
  folder, in `~/.coolscan-crops/` on the Mac, and never goes to GitHub: `hand-*.npz` (each crop drawn
  on the scanning screen with a tiny greyscale copy of the frame, about 10-20 KB), `library/` (small
  greyscale copies of Library pictures, so learning again is quick), `steps.jsonl` (every crop step,
  see below) and `history.json` (each time it learned). Delete both to start again.
- **Someone else who downloads the app** starts with your model and it keeps adapting to *their*
  crops: from 3 crops of theirs it learns again starting from your model's weights (pulled back
  towards them, so a few odd crops cannot undo them), and uses that adapted version only where it
  lands nearer their crops than your model does (or neither, if on their crops your model is no
  better than the built-in rule). Their adapted model is kept in their own `~/.coolscan-crops/`, never
  over the file in `models/`. Only the computer with a `models/.owner` file (your Mac; the file is
  not in git) writes `models/`. When a newer model comes with an update, theirs adapts again from it.
- **Thumbnails, previews and scans**: a crop is kept as shares of the frame, and each frame is made
  the same size (200 pixels) before it is looked at, so crops drawn on a thumbnail, a preview or a
  scan all count the same, and Auto crop works on each.
- **Negatives and finished pictures**: raw scans of negatives (colour, B&W, chromogenic) are turned
  into positives (their brightness mirrored) before they are learned from or cropped, so what it
  learns from finished pictures in the Library also crops negatives on the scanning screen.
- **Learning pictures** (the small greyscale copies): all kept by default, so it learns better as
  crops are added. **Delete learning pictures** (Settings, under Auto crop learning) deletes them;
  what was learned stays and Library crops are read from the Library again next time, but crops
  from the scanning screen can then not be learned from again. "Delete learning pictures after
  learning" (off by default) does that each time it has learned.
- **Every step, not only the final crop**: auto crop's box, each crop you keep (Done) and each crop
  you draw on the scanning screen is noted. The final crop is what it learns to make; the earlier
  steps you moved away from are learned as "not here". An auto crop kept unchanged teaches nothing and
  is left out. The Learning report shows the steps: how many pictures took more than one, which way
  you usually move auto crop's edges, and the way to the last few crops (auto → saved → saved).
- **Learning report** (Settings, Crop tab): a few plain lines (what it learned from, what is in
  use and how far its edges are from yours against the rule); under **More detail**, what the
  last learning took (seconds, processor time, the app's memory, GPU memory, GPU or processor);
  how long cropping a frame with it takes; and the earlier runs, to see it getting better.
- **Switch it off**: Settings, Crop tab, "Auto crop learns from my crops". Off: none of your crops
  is kept and nothing more is learned; Auto crop goes on using what it has. It all happens on your
  Mac: no picture and nothing learned from one is sent anywhere.
- **Reset to default** (same tab): forgets what was learned from your crops on this Mac and goes
  back to the model that came with the app from GitHub. On the Mac that makes the app's models
  (it has `models/.owner`) there is no other default, so the button changes nothing there. Auto crop's "cuts further in by" setting
  is not added to a learned crop (your own margin is in it already); "Left and right only" still is.

## Auto rotate that learns from your turns

Auto rotate learns which way up your pictures go (as they are, 90° counter-clockwise, 90° clockwise,
180°) from the turns you make, and turns new frames the same way.

- **What it learns from**: every frame you turn by hand on the scanning screen (thumbnails, previews,
  scans) and every picture you turn in the Library; also frames and pictures you crop by hand, since
  you looked at them and kept their turn on purpose. A turn auto rotate made itself and you left as it
  was is not learned from. Raw negatives are mirrored into positives first, so what it learns in the
  Library works on the scanning screen too.
- **One picture, one example; the latest turn wins**: a turn made on the thumbnail or preview and kept
  through the scan is one example (taken from the scan once it is made); turning it again after the
  scan replaces it, and turning the saved picture later in the Library replaces that.
- **Pictures already the right way up count too**, less surely: a frame scanned without a turn (0.4;
  0.7 on a strip where you turned other frames, so you looked), a Library picture you opened and left
  (0.3). A turn by hand (1) always replaces them. The kinds of turn are evened out (halfway) so the
  many upright pictures do not swamp the few turned ones.
- **"Turn every frame 180°"**: turns are counted from how the frame was shown, so with it on, a
  horizontal frame left alone counts as right after the roll's 180°, and a vertical frame learns its
  own 90° turn on top. Auto rotate then gives each frame its own turn on top of the roll's.
- **How**: each of the four ways a frame could be turned is looked at and scored for "the right way
  up" by a picture network (CNN) that looks at the pixels and at measured numbers (brightness from
  top to bottom, where the fine detail is, upright or lying lines, and which way you usually turn).
  It learns from 24 pictures on, on the GPU with MLX; without MLX nothing is learned from your turns.
  (A simple model and a small neural network were learned beside it until 26 November 2026; on real
  turns the picture network was clearly the best, so they were taken out.) "Auto rotate learns from my
  turns" (Settings, Auto rotate tab) switches the learning off without switching auto rotate off, and
  **Reset to default** there goes back to the turn model that came with the app.
- **When it turns by itself**: only once it is right more often than leaving frames as they are, only
  when it is 90% sure, and only when its sure answers were right at least 95% of the time on the
  check. Otherwise it suggests the turn under the picture (with a "Turn it" button), and in the
  Library viewer. The Library's **Auto rotate** (ticked pictures) turns those it is sure of and lists the rest.
- **Where it is kept**: like crop learning: `models/turn_model.json` (numbers only) and `turn_cnn.npz`,
  written only on the computer with `models/.owner`; small greyscale copies in `~/.coolscan-crops/turns/`
  (never on GitHub). Someone who downloads the app starts from your model and it adapts to their turns
  (kept in their own folder), used only where it is right more often on their pictures.
- **Settings**: "Auto rotate learns from my turns" (on by default; off: nothing kept, learned, turned or
  suggested), **Learn from my turns**, and its **Learning report** (how often each model is right,
  how often when sure, what learning took on the GPU). **Delete learning pictures** deletes its copies too.

[Back to the README](../README.md)

## Camera, aperture and shutter speed

- **Camera** belongs to the roll. Type it in the New roll window, or later in the **Camera** row under a
  roll's description in Scanned pictures (Save camera). It is kept in the roll's `Library.json` and
  written into the tags of the roll's finished pictures as Make and Model, the way a camera writes
  them, so Lightroom shows it as the camera. The scanner's name, which those tags held, moves to the
  file's XMP; the picture's details still list it, and it comes back if the camera is emptied.
  New scans of the roll get the camera as they are saved. RAW files are never changed.
- **ƒ/** (aperture) and **Shutter** are per picture, beside the picture under Photo taken. Type `5.6`
  or `f/5.6`; `1/125`, or `125` as on the camera's dial, or `2s` for whole seconds. They go into the
  file as FNumber and ExposureTime (EXIF and XMP). Empty a field to take it out again.
- A file that cannot be written (a RAW-only frame, a file Lightroom has written into) keeps them in the
  app's list only. Exports get all three either way, unless Metadata is "date and caption only" or "none".

## Photo taken, whole roll

Under a roll's description: type a year (`1988`) or a day (`1988-02-06` or `6.2.1988`) and press
**Set for all N pictures**. A year keeps each scan's month, day and time; a day puts the pictures one
second apart from 12:00, in name order. The date goes into the app's list (`Library.json`) and into the
files' tags (EXIF and XMP; pixels untouched). RAW files and files Lightroom has written into are not
changed: their date is kept in the app's list and put into exported copies. A picture whose date was
changed by itself (or with a few ticked others) keeps its own date when the roll's date is set again,
unless "also the pictures with a date of their own" is ticked.

## Tags, whole roll

Under **Photo taken, whole roll**: type one tag or several with commas between them and press
**Add to all N pictures**. Tags a picture already has stay. The line beside it says which tags are on
every picture and which on only some; **Take a tag off** removes one tag from every picture of the
roll. As with tags on ticked pictures, they go into the app's list (`Library.json`) and the files'
tags, and RAW files and files Lightroom has written into keep them in the app's list only.

Both rows work on the ticked pictures when some are ticked: the label then reads "Photo taken, 5 ticked
pictures" or "Tags, 5 ticked pictures" and the button "Set for the 5 ticked pictures". A date set that
way counts as the pictures' own date. With nothing ticked they work on the whole roll.
