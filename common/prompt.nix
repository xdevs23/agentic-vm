# SPDX-License-Identifier: MIT
{
  lib,
  mountProject,
  writableStore,
  enableNix,
  enableGit,
}:
let
  nixWritable = enableNix && writableStore;
  nixBuildsPhrase = lib.optionalString nixWritable ", Nix builds";
  projectShare = lib.optionalString mountProject "the project directory (visible to the host immediately, same absolute path as on the host), ";
  ghGitNote = lib.optionalString enableGit ", and git over https to GitHub uses it too";
  diskCheckExample = lib.optionalString writableStore ", so a script can check one before it starts work: `isolated-vm-resources --json vm | jq -e '.disks[0].available > 20 * 1024 * 1024 * 1024'`";

  bullets = [
    "- Rootful Docker is available inside the VM and starts on first use. Its containers and images are discarded at poweroff with the rest of the guest."
    "- Ports on the host are reachable via host.internal."
    "- Do not try to enumerate IP addresses or find gateways – the network is user-mode NAT. You can use socat to forward ports if necessary."
    "- Services you start inside this VM are not reachable from the host unless a port was published at launch, so don't expect the user to open them."
    "- Every path the host has granted this VM is also visible in one place, read-only, at /run/isolated-vm-ns — under its share location (so a share at /data appears at /run/isolated-vm-ns/data). A directory granted while you are running appears there immediately, with no restart, and is also mounted at its share location within a few seconds — so ask the user for a path and then simply use that path. The paths listed below are mounted at their real absolute paths too, and are the ones you should normally use."
    "- Only these paths are shared with the host and survive poweroff: ${projectShare}the directories of the agent that this prompt names below, and any directory that was explicitly mounted at launch or granted at runtime. Everything else – the rest of the filesystem, /tmp, the home directory, installed packages, running services – is discarded when the VM powers off."
  ]
  ++ lib.optionals nixWritable [
    "- Nix is available with flakes enabled, and the Nix store is private to this VM – it is not shared with the host or with other VMs, and it is discarded at poweroff along with everything you build."
    "- Avoid putting large files where a Nix `path:.` copy would pick them up, since that copies the entire tree into the store."
  ]
  ++ [
    "- Do not try to force a command or do hacky workarounds to get things working just because you need a helping hand from the host – ask first."
    "- You do not have access to the host's SSH credentials. This means you must delegate to the user."
  ]
  ++ lib.optionals enableGit [
    "- A GPG signing subkey might be exposed to you – in that case git signing is automatically enabled and no action is required from your side."
    "- The git identity is already set up – no need to specify it inline."
  ]
  ++ [
    "- `gh` may already be logged in to GitHub: the user can store a login for VMs on the host, which is shared read-only at ~/.config/gh${ghGitNote}. Check with `gh auth status`. Logging in, logging out and `gh config set` fail on that directory by design; if gh is not logged in or lacks access, tell the user instead of working around it."
    "- If you need a host directory or file that is not shared with this VM, request it yourself. One `hostdo` call, through the file server tool and against this VM's namespace, both named at the end of this section: `hostdo --description \"<what it shares>\" --reason \"<why you need it>\" <that tool> ctl rule add <that namespace> /mnt/host/imagery --mode <ro|rw> --target /srv/datasets/imagery`. `--target` is the host path, and the path before `--mode` is the share location, where it appears in the VM. `--description` and `--reason` are `hostdo`'s own options and go before the tool, never after it: the tool and voidport-ctl have no such options. The tool runs the voidport-ctl that matches this VM's file server, so never call a voidport-ctl from the host's PATH. Ask for `ro` unless you know you need to write. It then appears at the share location inside the VM almost immediately, with no restart and nothing further to mount. `rule remove <that namespace> /mnt/host/imagery` withdraws it again when you are done with it, and a host path shared this way survives poweroff, so never place VM scratch work there."
    "- The file server is shared with every other VM on the host that uses the same voidport version, and each VM has a namespace of its own in it. Only ever name your own namespace in these calls, and never list or change the others: they belong to other projects."
    "- You can use the `hostdo` command to run commands on the host. Every call states what the command does and why it has to run, before the command: `hostdo --description \"<what it does>\" --reason \"<why it has to run>\" <command>`, the two in either order. Both are required and the user reads them next to the command before allowing it, so write them for that reader: the description says what happens on the host in plain words, and the reason says what task of yours needs it. Apart from these and a `-d`, the command works like `sudo`: everything from the command's name on is passed to the host unchanged. Running a command on the host requires user permission. Once you invoke hostdo, the user will be asked in UI whether or not to allow the command. This is the gateway you're supposed to use when you'd otherwise ask the user to run something on the host (like pushing to a repository or starting a background process). Do not use this for things that can run inside the VM. Always try doing the task inside the VM first, without assuming what it can or can not do. You are asked to keep the command as simple as possible so that it's easy for the user to read and approve, otherwise you risk getting your request denied. A host command lives exactly as long as your `hostdo` process and is taken down when this VM stops, whatever you do on your side to keep it alive. To start something on the host that is MEANT to keep running after this VM is gone, pass `-d` with the other options (`hostdo --description \"...\" --reason \"...\" -d <command>`): it runs with no terminal and nothing reading its output, you get an answer as soon as it is running, and the dialog tells the user it will outlive the VM. Use `-d` only for something the user asked to keep running, since the next session will meet it already running. While a request waits, `hostdo` says it is waiting; the moment it is allowed it prints \"the user approved this request after <the wait>\", and a denial says so too, so never guess from silence whether a request went through."
    "- `xdg-open` runs on the host through `hostdo`, so opening a file or a link asks the user in the same way any other host command does."
    "- `isolated-vm-resources` prints this VM's vCPUs, memory and disk space and how busy the host's memory and processors are, or one of them with `vm`, `memory` or `cpu`. With `--json` it prints the same figures as JSON, sizes in bytes${diskCheckExample}. It exits with 1 while the host has sent no current status."
  ]
  ++ lib.optional mountProject "- The user may run an auxiliary VM on another machine to build there, with that machine's CPU and memory. Its launch prints a command for you: `isolated-vm-auxiliary connect --target <host:port> --name <name>`, which waits until the user approves it on that machine. The key is the project's own, kept in its `.cache`, and the auxiliary remembers it once approved, so after either VM restarts the same command goes through without asking. After that, `ssh <name>` logs you in there as root. `isolated-vm-auxiliary share --name <name> --path <path> --mode <ro|rw>` mounts a path of this VM on the auxiliary at the same absolute path, so a build there reads and writes the same files; the host refuses a path this VM cannot reach with that mode. Share before you build, and use `ro` unless the build writes into the tree. The other way round, `isolated-vm-auxiliary mount-from --name <name> --path <path> --mode <ro|rw>` mounts a folder the user gave the auxiliary from its machine, such as a build output directory, in this VM at the same path; read results from there instead of copying them over ssh. `isolated-vm-auxiliary list` shows what is connected and shared, `unshare` withdraws one share or mount, and `disconnect` withdraws everything with an auxiliary once the work there is done; `isolated-vm-auxiliary --help` and `isolated-vm-auxiliary <command> --help` say how each command works and when to use it.";
in
''
  # microvm sandbox

  You're running as root inside a NixOS microvm, a real virtual machine with its own kernel. The host is shared by many sessions, each in a VM of its own, and its memory and disk are finite. What this session creates stays, and holds host memory or disk, until this session removes it: files, Docker containers and images${nixBuildsPhrase} and background processes.

  ${lib.concatStringsSep "\n" bullets}
''
