import type { ToolSpec } from "claude-code";
import { hostCpu, hostMemory, vmResources } from "./report/answers";
import type { Published } from "./report/status";

const PLUGIN = "vm-host";

export const toolName = <Name extends string>(
  name: Name,
): `mcp__${typeof PLUGIN}__${Name}` => `mcp__${PLUGIN}__${name}`;

export type VmTool =
  | { spec: ToolSpec; kind: "read"; answer: (published: Published) => string }
  | { spec: ToolSpec; kind: "release" };

export const TOOLS: readonly VmTool[] = [
  {
    spec: {
      name: "host_memory_usage",
      description:
        "Shows the memory of the host machine this VM runs on: how much is used, available and free, " +
        "how much tasks on the host wait on memory, and how much of it this VM holds compared with the " +
        "other VMs, and in this VM what files on tmpfs and ramfs take and the processes holding the most. Use it " +
        "before starting memory-heavy work such as large builds, test suites or several dev servers at " +
        "once.",
      isDeferred: false,
    },
    kind: "read",
    answer: hostMemory,
  },
  {
    spec: {
      name: "host_cpu_usage",
      description:
        "Shows how busy the processors of the host machine this VM runs on are: the share of time spent " +
        "in user, system, I/O wait and the other states over the last few seconds, the core count, the " +
        "load average, and how much tasks wait on the processors and on I/O. Use it to decide how much " +
        "work to run in parallel.",
      isDeferred: false,
    },
    kind: "read",
    answer: hostCpu,
  },
  {
    spec: {
      name: "vm_resources",
      description:
        "Shows what this VM has to work with: its vCPUs, the memory it was started with, how much of " +
        "that the host currently holds back, the memory still available inside the VM, the space " +
        "used and left on its disk and on the host disks that contain its disk image and the " +
        "project share, and the memory taken by files on tmpfs and ramfs. Tools inside the VM such as free " +
        "do not show what the host holds back.",
      isDeferred: false,
    },
    kind: "read",
    answer: vmResources,
  },
  {
    spec: {
      name: "release_memory",
      description:
        "Asks the host to take back the memory this VM is not using: the VM drops its file caches and " +
        "the host takes back what that freed. Use it after memory-heavy work such as a large build or " +
        "test run, once its processes have exited. Nothing running is stopped. The result arrives as a " +
        "message within about a minute.",
      isDeferred: false,
    },
    kind: "release",
  },
];
