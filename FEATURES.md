# What Blood OS can do today

> Blood OS is a port of [Mind OS](https://github.com/AndriiDiakun/mind_os) by Andrii Diakun, and these features are its
> design. The port has been tested in QEMU, and briefly on two real computers (see the README). This is a changed version of the original's list.

Blood OS starts straight from a USB stick or an internal disk — there is no other operating system
underneath. It is an experimental system for looking inside a PC, working with its files and running
small programs. It is not a replacement for Windows, macOS or Linux yet.

## See what is inside the computer

- The processor, its cores, memory, screen and firmware.
- Every drive with its real capacity, partitions and filesystems.
- USB controllers, ports, keyboards, mice, flash drives and touchpads.
- Devices can be connected or removed while the system is running; a moved device is picked up again
  without a reboot, and a flash drive comes back under the same letter.
- A boot journal is saved to the disk the system started from.

## Work with files

- Read and write FAT16/FAT32 and exFAT drives, read NTFS; internal disks and USB sticks work the same
  way.
- Large fragmented files on NTFS are read completely.
- Folders, long names, Cyrillic names, MBR and GPT disks.
- Browse, open, create, edit and delete files and folders.
- Copy and move files between folders and drives; a folder or drive root as the destination keeps the
  original file name, and exFAT drives accept files larger than 4 GB.
- A finished copy is made safe to remove, so a flash drive can be unplugged as soon as the copy is done.
- A full-screen text editor with saving, copy and paste, a movable cursor and an unsaved-changes
  warning.
- A pager for long output and large files, scrolled with the mouse wheel.
- Each program keeps its own current folder.
- Locked BitLocker volumes are shown clearly as locked.
- The real read speed of a drive can be measured.

## Work with local AI models

- Models run on **MindLM**, the inference engine Andrii Diakun wrote for Mind OS: local files run offline with no host OS underneath.
- Runs single-file GGUF models from the Qwen2.5-Coder, Llama 3.2, SmolLM2, Gemma 3, Mistral/Ministral, Qwen3, DeepSeek-R1-Distill and Phi 4 families. The README lists the file requirements.
- Other model types, image input and split model files are not supported; incompatible files are rejected before loading.
- Inspect a model file and check its structure and integrity, with progress while reading.
- Chat with a local model loaded into memory. The system shows the real model name and supported context, keeps the conversation as `You:`/`AI:` turns, and prints the answer word by word.
- The conversation is remembered within the model context; `reset` starts a new one. Longer conversations fit comfortably in memory.
- Answers use the sampling settings recommended in each model's official documentation by default; `--temp F`, `--top-p F`, `--top-k N`, `--seed N`, `--repeat-penalty F` and `--repeat-last-n N` override them, and `--bench` forces deterministic greedy decoding for repeatable comparisons.
- Answers are not cut at a fixed length; they continue until the model finishes or the context is full.
- While an answer is being written, only Esc is accepted: the first press stops it, the second ends the chat with a short goodbye. Esc during loading cancels the load and releases the memory.
- An optional speed line shows how fast the model generates and how much context is used; `-n N` stops an answer at N tokens and `--ids` prints the generated token ids.
- `--log <file>` saves each chat turn's text, speed, context and token ids to a file on the boot drive for later comparison.
- Long conversations can be scrolled with the mouse wheel, Ctrl+Up/Ctrl+Down or Page Up/Page Down.
- A model that does not fit in memory is reported immediately, with the memory it needs and the memory available.
- The conversation starts with a fast default context, shows the active context out of the model's supported context with a hint for increasing it, and `-c N` or `--ctx N` sets a larger or smaller size up to the model's limit and available memory.
- Models with optional thinking, such as Qwen3, start with thinking off. The loaded model shows whether thinking is on and how to enable it, and `--think` turns thinking on for that chat. DeepSeek always thinks; the loaded model says so and it cannot be turned off. Other models report that thinking is not supported.
- While a large model frees memory after the chat exits, the terminal shows an unloading message with elapsed time so the wait is visible.
- Everything runs offline; model data never leaves the machine.

## Use the system

- A live dashboard with the processor, memory, drives, USB state and recent events.
- The system uses all available processor cores.
- A command line with help, unique command history and full-line editing: move with the arrow keys or
  Home/End, delete with Backspace/Delete and correct a typo in the middle of a line; each command is
  separated by a blank line and its output scrolls the transcript up. Tab finishes a command, a
  file or folder where the command takes one, or a program in `APPS`, or shows the ones that match.
- Select text with the mouse and press `Ctrl+C` to copy it in the shell, recovery console and pager;
  `Ctrl+V` pastes a single-line command into the command line, so a command read from a file can be
  reused without retyping.
- Files can be copied, moved and deleted from the command line; copies show progress, and Esc cancels a copy and removes the partial file.
- English and Ukrainian interface, with English and Ukrainian typing layouts switched independently.
- Two terminal themes: `theme toon`, a landscape in flat colours, and `theme classic` with a flat background; the theme applies for the current session.
- System information, uptime, language, keyboard layout, screen clearing, reboot and shutdown.
- `chat --version`, the chat log header and `info`/`about` show the version of the running app and the build stamp; an app's version changes only when that app changes.
- Also runs in QEMU, so it can be tried without a spare PC.
- The `about` command shows the licence, the author of Mind OS and the author of the port, with both sources.
- Built-in programs live in the `APPS` folder as `.mxe` files and are found first by name from any folder.

## Use the network

- `net on` turns on a USB Ethernet adapter and asks the network for an address; `net` shows the state and `net off`
  turns it off. After every start the network is off.
- `ping <address>` checks whether another computer answers.
- `get <address>` shows a page as text; `get <address> <file>` saves it. An existing file is replaced only with `-y`, and
  a download that breaks off leaves no file behind. Esc cancels.
- Only `http://` works. It is not encrypted: others on the way can read and change it.
- The adapter has to follow the CDC Ethernet standard and be connected to an xHCI (USB 3) controller. Many
  adapters use a protocol of their own and are not recognised. Tested in QEMU only.
- Nothing listens for connections, and nothing is answered while no network command runs.

## Run Linux, Node-RED and a browser

For this the stick needs the image `linux`, and the computer an Intel processor with VT-x or an AMD processor with AMD-V (SVM), a feature that often has to be
switched on in the firmware. So far it has run in QEMU only.

- `linux` starts Linux and shows its screen: Node-RED, where you connect boxes to make things happen, in the browser
  Ladybird. Ctrl+Alt+B brings you back to Blood OS, and `linux` to Linux again.
- At the first start Blood OS shows the password for Node-RED. Write it down; `linux password` makes a new one.
- `linux ls -la` runs a command in Linux and shows what it says, and `linux stop` turns Linux off. Your files stay.
- `login on` locks Blood OS from the next start until you sign in to Node-RED. It keeps curious people away from the
  screen, but does not encrypt the stick, and holding F11 at the start opens the recovery console.
- With a USB network adapter, `linux start lan` opens Node-RED to the other computers in your network.
- The image `home` has Home Assistant as well, a home centre for lights, sensors and other devices in your network. Node-RED, and Grocy
  for your stocks and shopping lists, are in its sidebar. You sign in once, with the user `admin` and the same password, and that also
  opens Blood OS. It can't use Zigbee, Z-Wave or Bluetooth sticks, and has no add-on store.
- If Home Assistant does not start, the sign-in of Node-RED appears after about four minutes, so nobody is locked out.
- If you chose them for the stick, the browser Chromium is used instead of Ladybird, and `linux cargo` builds Rust programs.

## Run programs safely

- Programs run separately from the system core and cannot read or change its memory.
- A program cannot run memory it has just written, and each launch is placed at a random address so programs do not share fixed locations.
- Every program has its own number, memory and open files.
- A program may set up the terminal, but not restart or power off the machine; only the shell has those
  rights. It can read and write the same files as the shell, so run only trusted programs.
- Each program's calculations stay separate when the system switches between programs.
- Several programs can run at once and share processor time, so a program that never finishes cannot
  freeze the shell.
- A failing program is stopped and reported; the rest of the system keeps running.
- When a program ends, the shell shows a non-zero exit code and stays ready.
- While a program is closing, keystrokes are ignored until the shell prompt appears, so text cannot appear on the wrong line.
- Programs can open, read, write, copy, move and delete files on mounted drives.
- Small demo programs are included.

## Recover and diagnose

- Hold F11 during the boot animation to open a recovery console even if the normal shell cannot start.
- The recovery console shows the live dashboard and pages long output.
- Logs, USB state, memory and processor information are available.
- The latest system log can be saved to the boot disk with `savelog` from the shell or recovery console.
- A deliberate fault can show that the system catches it and keeps running.
- The file tools and the editor work in recovery too.
- Returning to the normal system does not need a reboot.

## Try it without risk

- Started from a USB stick, the system is in safe test mode: only that stick can be written. If it cannot tell
  which drive it started from, it writes to none.
- Installing and changing boot entries are refused in this mode. `safe off` in the recovery console ends it until
  the next start.
- `hwtest` lists the processor with its temperature (Intel; AMD families 17h and 19h), whether it can run Linux inside, screen, drives, controllers and network cards, and which keyboards and pointers have
  answered. The same report is saved to the stick as `HWTEST.TXT`, without serial numbers or network addresses.

## Turn the picture

- `rotate right`, `rotate left` and `rotate flip` turn the picture from how it is now; `rotate 0`, `90`, `180` and `270` count
  clockwise from the screen's own top. `rotate` alone shows the present turn. It works in the recovery console too.
- On a Steam Deck the picture lies on its side at first; `rotate right` is the one for it.
- The choice is kept as `SCREEN.CFG` on the boot drive, together with the size of the screen: on a computer with another
  screen the same stick starts upright. The first seconds of the start are still shown unturned.
- The mouse follows the turned picture. A touch screen does not yet. Linux inside takes the new shape when it starts the next time.

## Choose what is on the stick

- Three images: `mini` is the system alone, `core` adds the AI chat, test programs and samples, `full` adds the rest.
- Single modules can be added or left out, and files of your own, such as a model, can go on the image.
- `lua FILE` runs a Lua program that can read and write files and ask for input. `view FILE` shows a Markdown text with
  its headings, lists and tables.

## Install (optional)

- The running system can be copied to a FAT32 EFI partition on an internal disk and added to the
  boot menu.
- The target disk is always chosen explicitly; nothing is formatted or repartitioned silently.
- The copy and its boot entry can be removed cleanly.

## What's next

- Encrypted pages (`https://`).
- Recognizing the boot stick on the first real computer, and a list of machines that work.
- Running out of kernel memory should stop one task and not the machine.
- Faster answers: on recent processors the engine is slower than the original's.
