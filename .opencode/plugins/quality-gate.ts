import type { Plugin } from "@opencode-ai/plugin";

const PROTECTED_PATHS = [
  "sensor.py",
  ".sensor/",
  ".githooks/",
  ".opencode/",
  "tests/",
];

export const QualityGatePlugin: Plugin = async () => {
  return {
    "tool.execute.before": async (input, output) => {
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

        if (PROTECTED_PATHS.some((p) => cmd.includes(p))) {
          throw new Error(
            "Bloqueado: não é permitido acessar ou modificar arquivos protegidos via bash."
          );
        }
      }

      if (input.tool === "edit" || input.tool === "write") {
        const filePath = String(output.args?.filePath ?? "");

        if (PROTECTED_PATHS.some((p) => filePath.includes(p))) {
          throw new Error(
            `Bloqueado: o arquivo '${filePath}' é protegido pelo quality gate.`
          );
        }
      }
    },
  };
};
