import type { Plugin } from "@opencode-ai/plugin";

export const QualityGatePlugin: Plugin = async () => {
  return {
    "tool.execute.before": async (input, output) => {
      // 1. Bloqueia tentativas de pular o pre-commit ou mexer na config de hooks
      if (input.tool === "bash") {
        const cmd = String(output.args?.command ?? "");

        if (/git\s+commit\b.*(--no-verify|\s-n\b)/.test(cmd)) {
          throw new Error(
            "Bloqueado: não é permitido usar --no-verify (-n) para pular o sensor."
          );
        }

        if (/git\s+config\b.*core\.hooksPath/.test(cmd)) {
          throw new Error(
            "Bloqueado: não é permitido alterar core.hooksPath."
          );
        }
      }

      // 2. Bloqueia edição direta em arquivos protegidos
      if (input.tool === "edit" || input.tool === "write") {
        const filePath = String(output.args?.filePath ?? "");
        const protectedPaths = [
          "sensor.py",
          ".sensor/",
          ".githooks/",
          ".opencode/",
          "tests/",
        ];

        if (protectedPaths.some((p) => filePath.includes(p))) {
          throw new Error(
            `Bloqueado: o arquivo '${filePath}' é protegido pelo quality gate.`
          );
        }
      }
    },
  };
};
