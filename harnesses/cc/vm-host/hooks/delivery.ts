import type { EngineInterface, On } from "claude-code";

export class Delivery {
  private held: string[] = [];
  private turnId: string | undefined;

  hold(text: string): void {
    this.held.push(text);
  }

  take(): string[] {
    const held = this.held;
    this.held = [];
    return held;
  }

  started(turnId: string): void {
    this.turnId = turnId;
  }

  completed(turnId: string): void {
    if (this.turnId === turnId) {
      this.turnId = undefined;
    }
  }

  get isTurnRunning(): boolean {
    return this.turnId !== undefined;
  }
}

export async function submitWhileIdle(
  $: EngineInterface,
  delivery: Delivery,
): Promise<void> {
  if (delivery.isTurnRunning) {
    return;
  }
  const held = delivery.take();
  if (held.length > 0) {
    await $.prompt.submit({ text: held.join("\n\n") });
  }
}

export function attachDelivery(on: On, delivery: Delivery): void {
  on("turn.start", async ($, e, next) => {
    if (e.agentId === undefined) {
      delivery.started(e.turnId);
    }
    return next(e);
  });

  on("turn.complete", async ($, e, next) => {
    const completed = await next(e);
    if (e.agentId === undefined) {
      delivery.completed(e.turnId);
    }
    return completed;
  });

  on("tool.call", async ($, e, next) => {
    const called = await next(e);
    if (e.agentId !== undefined || called.deny !== undefined) {
      return called;
    }
    const held = delivery.take();
    if (held.length === 0) {
      return called;
    }
    return { ...called, context: [...(called.context ?? []), ...held] };
  });
}
