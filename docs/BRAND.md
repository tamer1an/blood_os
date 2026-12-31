# Blood OS brand guide

A page with everything in one view is [brand/brand-book.html](brand/brand-book.html). The colours live in
`blood/common/palette.blood`, the mascot in `blood/os/mascot.blood`, and `python -m scripts.brand` draws the logo
files from them, so the system and its brand cannot drift apart (`tests/test_brand.py`).

## What it stands for

Blood OS is an experiment that says openly what it is: a port, by one person, of another person's system, in a
language few have heard of. The look is a cartoon because that is honest too. It is friendly, plain about what works,
and does not pretend to be a finished product.

- **Name.** "Blood OS", two words, capital B and OS. Files and links use `blood_os`. Never "Mind OS Blood".
- **One line.** "A port of Mind OS by Andrii Diakun from Rust to Blood." It goes wherever the name appears for the
  first time in a text, such as the repository description and the README. Pictures with the logo say only "A port of
  Mind OS from Rust to the Blood language".
- **Pages.** Under the logo stands only "A port of Mind OS". The small text at the bottom of the page gives the rest:
  Mind OS is by Andrii Diakun, in Rust, and Blood OS is its port to Blood.
- **Blood** is the programming language. No gore, no medicine, no horror.

## Kraplia

Kraplia (крапля, "drop"; say "KRAP-lya") is the character of the system. While the system starts, the drop fills up:
it shows progress and is not decoration.

- Always red with an ink outline, standing upright, lit from the upper left.
- It may look around, blink, squash and stretch by a few percent. It never points, speaks or sells.
- It smiles while working and opens its mouth when done. It does not appear on errors or on the panic screen: a
  stopped machine is not funny.
- Below 24 pixels use the drop without a face.

## How things are drawn

The techniques are those of classic vector cartoons, as taught for example by
[CartoonSmart](https://cartoonsmart.com/cartoonsmart-classics-the-cartoonist-collection-index/): a character that
carries the brand, inked lines that change in thickness, flat colour with shading on top, a retro sign for a name,
scenery in layers. None of their material is used. In the kernel they become five rules:

1. **Ink first.** Every raised thing has an outline in `INK`, heavier on the lower right.
2. **Two tones.** One flat colour and one shaded side. No gradients, no glow, no transparency.
3. **Hard shadow.** Buttons and lettering throw a solid shadow down to the right, as if printed.
4. **Brush lines.** Long lines are thin at the ends and thick in the middle.
5. **Quiet scenery.** Moon and hills differ from the sky by a few steps only. Text is the subject.

Everything is drawn with whole numbers at start-up; there are no picture files in the kernel.

## Colours

| Token | Hex | Used for |
|---|---|---|
| `INK` | `#120917` | Outlines and hard shadows; the darkest colour on the screen |
| `BACKGROUND` | `#23142B` | Night sky: the ground of everything |
| `MOON` | `#341F3D` | Lit side of the moon |
| `MOON_SHADE` | `#2C1A35` | Shaded side of the moon |
| `HILL_FAR` | `#2A1834` | Far hills |
| `HILL_MID` | `#21122A` | Middle hills |
| `HILL_NEAR` | `#1A0D21` | Near hills, printed dots |
| `SURFACE` | `#3E2448` | Buttons, menus, the disc behind Kraplia |
| `BORDER` | `#744E80` | Brush line under the header, underlines |
| `ACCENT` | `#FFC94D` | Prompt, section names, pressed buttons, progress |
| `ACCENT_DIM` | `#D69830` | Shaded side of the progress bar |
| `TEXT` | `#FFF4E3` | Text, shine |
| `MUTED` | `#CFBAD3` | Second level text |
| `FAINT` | `#B098B8` | Labels and hints |
| `TITLE` | `#8FE3CF` | Headings, storage |
| `SUCCESS` | `#A6E268` | Done, the active drive |
| `WARNING` | `#FFA552` | Reserved for warnings |
| `ERROR` | `#FF8F96` | Errors |
| `SELECTION` | `#583464` | Marked text |
| `WHITE` | `#FFFFFF` | Whites of the eyes |
| `BLOOD` | `#E5383B` | Kraplia, the word Blood |
| `BLOOD_SHADE` | `#A61E2E` | Kraplia's shaded side |
| `BLOOD_LIGHT` | `#FF7A70` | Cheeks, tongue, surface of the blood, USB |
| `EMPTY` | `#602C46` | The part of Kraplia that is not full yet, empty track |
| `EMPTY_SHADE` | `#482038` | Its shaded side |

Text on the landscape and on buttons keeps a contrast of at least 4.5 to 1, which the tests check. Colour never
stands alone: a finished stage also has a tick, an error also says what went wrong. `theme classic` offers a flat
background.

## Lettering

The name is set in Logisoso, the kernel's own title font (Mathieu Gabiot, SIL OFL 1.1), with an ink outline and a
hard shadow; "Blood" in red, "OS" in cream. The terminal uses the X11 "misc-fixed" fonts. For pages and documents use
any plain sans serif; do not set the name in another font, use the logo file.

## Files

| File | For |
|---|---|
| [`brand/logo.svg`](brand/logo.svg) | Kraplia and the name: README, pages, slides |
| [`brand/icon.svg`](brand/icon.svg) | Round icon: avatars, app lists |
| [`brand/mascot.svg`](brand/mascot.svg) | Kraplia alone |
| [`brand/drop.svg`](brand/drop.svg) | Small sizes: tab icon, lists |
| [`brand/social-preview.png`](brand/social-preview.png) | Link previews, 1280×640 |

Leave free space of half a drop's width around the logo. Do not stretch, turn, recolour or put it on a busy picture.
On light ground it works as it is, because the ink outline carries it.

## Words

- Say what was tested and where: "tested in QEMU". Do not say "fast", "secure" or "production".
- Name both people: Andrii Diakun for Mind OS and MindLM, Andrii Trybynenko for the port.
- Results of the Rust version are called "upstream results" and never stand next to the port's logo.
- Short sentences, no exclamation marks. English and Ukrainian have the same content.

**Repository description:** "Port of Mind OS by Andrii Diakun from Rust to the Blood language: an experimental x86-64
operating system with a UEFI loader, isolated programs and local AI models. Not the original project, not endorsed by
its author. Tested in QEMU."

**Topics:** `operating-system` `osdev` `blood-lang` `uefi` `x86-64` `kernel` `fork` `language-port` `gguf` `bare-metal`

## Rights

Logo, mascot and brand pictures: Andrii Trybynenko, CC BY 4.0. A changed version of the system takes its own name
and logo. The name and logo of Mind OS belong to Andrii Diakun and are not part of this brand; they are used only to
name the original ([FORKING.md](../FORKING.md)).
