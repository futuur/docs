export const McpConfigBuilder = () => {
  const [tab, setTab] = React.useState("claude-code");
  const [pub, setPub] = React.useState("");
  const [copyState, setCopyState] = React.useState("idle");

  const pk = pub.trim();
  const filled = pk !== "";
  const publicValue = pk || "your_public_key";
  // Never collect the private key here: scripts on the hosting page could read it.
  const privatePlaceholder = "REPLACE_WITH_YOUR_PRIVATE_KEY";

  // No quoting style is safe in bash, PowerShell and CMD alike, so only emit values that need none.
  const shellSafe = /^[A-Za-z0-9+/=_.:-]*$/.test(pk);
  const hasOutput = tab !== "claude-code" || shellSafe;

  // Keep "--" quoted: in PowerShell, npm's claude.ps1 script drops a bare --.
  const ccCommand =
    `claude mcp add --env FUTUUR_PUBLIC_KEY=${publicValue} --env FUTUUR_PRIVATE_KEY=${privatePlaceholder} --transport stdio futuur "--" npx -y @futuur/futuur-mcp`;

  const jsonConfig = JSON.stringify(
    {
      mcpServers: {
        futuur: {
          command: "npx",
          args: ["-y", "@futuur/futuur-mcp"],
          env: {
            FUTUUR_PUBLIC_KEY: publicValue,
            FUTUUR_PRIVATE_KEY: privatePlaceholder,
          },
        },
      },
    },
    null,
    2
  );

  const switchTab = (t) => {
    setTab(t);
    setCopyState("idle");
  };

  const copy = async (text) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopyState("copied");
      setTimeout(() => setCopyState("idle"), 2000);
    } catch {
      setCopyState("failed");
    }
  };

  const labelStyle = {
    display: "block",
    fontSize: "13px",
    fontWeight: 600,
    marginBottom: "6px",
    color: "#fafafa",
  };

  const inputStyle = {
    width: "100%",
    padding: "8px 12px",
    borderRadius: "8px",
    border: "1px solid #52525b",
    background: "#27272a",
    color: "#fafafa",
    fontFamily: "ui-monospace, monospace",
    fontSize: "13px",
    boxSizing: "border-box",
    outline: "none",
  };

  const hintStyle = {
    marginBottom: "12px",
    fontSize: "12px",
    color: "#a1a1aa",
    lineHeight: 1.5,
  };

  const footerStyle = {
    marginTop: "12px",
    marginBottom: 0,
    fontSize: "12px",
    color: "#a1a1aa",
    lineHeight: 1.8,
  };

  const TABS = [
    { id: "claude-code", label: "Claude Code" },
    { id: "claude-desktop", label: "Claude Desktop" },
    { id: "cursor", label: "Cursor" },
  ];

  const warningStyle = { ...hintStyle, color: "#fbbf24" };

  const mergeHint = (
    <>
      If the file is empty, paste the whole block. Otherwise merge it and keep your existing settings: if a top-level{" "}
      <code style={{ color: "#e4e4e7" }}>"mcpServers"</code> is already there, add only the{" "}
      <code style={{ color: "#e4e4e7" }}>"futuur"</code> entry inside it.
    </>
  );

  const renderBlock = (content, onCopy, buttonLabel) => (
    <div
      style={{
        position: "relative",
        overflow: "auto",
        borderRadius: "8px",
        background: "#09090b",
        padding: "48px 16px 16px",
        opacity: filled ? 1 : 0.85,
      }}
    >
      <pre
        style={{
          margin: 0,
          fontFamily: "ui-monospace, monospace",
          fontSize: "12px",
          lineHeight: 1.6,
          color: "#e4e4e7",
          whiteSpace: "pre-wrap",
          overflowWrap: "anywhere",
        }}
      >
        {content}
      </pre>
      <button
        type="button"
        style={{
          position: "absolute",
          top: "10px",
          right: "10px",
          padding: "6px 12px",
          fontSize: "12px",
          fontWeight: 600,
          borderRadius: "6px",
          border: "none",
          background: "#52525b",
          color: "#fafafa",
          cursor: filled ? "pointer" : "not-allowed",
          opacity: filled ? 1 : 0.5,
        }}
        disabled={!filled}
        onClick={onCopy}
      >
        {copyState === "copied" ? "Copied" : buttonLabel}
      </button>
    </div>
  );

  return (
    <div
      className="not-prose"
      style={{
        position: "relative",
        margin: "24px 0",
        padding: "20px",
        borderRadius: "12px",
        border: "1px solid #3f3f46",
        background: "#18181b",
      }}
    >
      <style>{`
        #futuur-mcp-public-key::placeholder { color: #71717a; opacity: 1; }
      `}</style>
      <input
        type="text"
        name="email"
        autoComplete="email"
        tabIndex={-1}
        aria-hidden="true"
        style={{ position: "absolute", width: 0, height: 0, opacity: 0, pointerEvents: "none" }}
        defaultValue=""
      />

      <div style={{ marginBottom: "20px" }}>
        <label htmlFor="futuur-mcp-public-key" style={labelStyle}>Public key only</label>
        <input
          id="futuur-mcp-public-key"
          name="futuur-mcp-public-key"
          style={inputStyle}
          value={pub}
          onChange={(e) => {
            setPub(e.target.value);
            setCopyState("idle");
          }}
          placeholder="paste your public key"
          spellCheck={false}
          autoComplete="off"
          autoCorrect="off"
          autoCapitalize="off"
          data-lpignore="true"
          data-1p-ignore="true"
          data-form-type="other"
        />
        <p style={{ ...hintStyle, marginTop: "6px", marginBottom: 0 }}>
          Do not paste your private key anywhere on this page. You add it on your own machine.
        </p>
      </div>

      <div style={{ display: "flex", gap: "2px", marginBottom: "16px", borderBottom: "1px solid #3f3f46" }}>
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => switchTab(t.id)}
            style={{
              padding: "8px 14px",
              fontSize: "13px",
              fontWeight: 600,
              border: "none",
              borderBottom: tab === t.id ? "2px solid #d97757" : "2px solid transparent",
              background: "transparent",
              color: tab === t.id ? "#fafafa" : "#71717a",
              cursor: "pointer",
              marginBottom: "-1px",
            }}
          >
            {t.label}
          </button>
        ))}
      </div>

      {hasOutput && !filled && (
        <p style={hintStyle}>
          Paste your public key above. The output updates as you type, and copying unlocks once it is filled in.
        </p>
      )}
      {hasOutput && (
        <p role="note" style={warningStyle}>
          The output below does not work until you replace{" "}
          <code>{privatePlaceholder}</code> with your private key on your own machine.{" "}
          {tab === "claude-code" ? (
            <>
              Do this before you run the command. Only use the command if your private key contains nothing but letters, digits and{" "}
              <code>+ / = _ . : -</code>, because a terminal could misread anything else. Running it may save the key in your shell history.
            </>
          ) : (
            <>
              Do this in the config file before you save it, and keep the double quotes around the key. A key that contains a double quote or backslash will not work if you paste it in as is.
            </>
          )}{" "}
          Your clipboard may also keep the key after you copy it. Do not share the edited {tab === "claude-code" ? "command" : "JSON"}, or commit a config file that contains the key.
        </p>
      )}
      {hasOutput && filled && copyState === "failed" && (
        <p role="alert" style={warningStyle}>
          Your browser blocked the copy. Select the text below and copy it manually.
        </p>
      )}

      {tab === "claude-code" && (
        <div>
          {shellSafe ? (
            renderBlock(ccCommand, () => copy(ccCommand), "Copy command")
          ) : (
            <p role="alert" style={warningStyle}>
              No command generated. The public key contains a space or another character that a terminal could misread. This picker only builds a Claude Code command from keys made of letters, digits and{" "}
              <code>+ / = _ . : -</code>. Check that you copied the key correctly. If it is correct, this picker does not support it for Claude Code yet.
            </p>
          )}
          <p style={footerStyle}>
            Requires the{" "}
            <a href="https://docs.anthropic.com/en/docs/claude-code" style={{ color: "#93c5fd", textDecoration: "underline" }}>
              Claude Code CLI
            </a>.{" "}
            {shellSafe && (
              <>
                Run the command from your project directory to add Futuur to that project only. To add it to all your projects, insert{" "}
                <code style={{ color: "#e4e4e7" }}>--scope user</code> right after <code style={{ color: "#e4e4e7" }}>claude mcp add</code>. On Windows, use PowerShell or CMD, because Git Bash can change a key that contains{" "}
                <code style={{ color: "#e4e4e7" }}>/</code>.
              </>
            )}
          </p>
        </div>
      )}

      {tab === "claude-desktop" && (
        <div>
          {renderBlock(jsonConfig, () => copy(jsonConfig), "Copy JSON")}
          <p style={footerStyle}>
            In Claude Desktop, open <strong style={{ color: "#e4e4e7" }}>Settings → Developer → Edit Config</strong>. {mergeHint} Save, then restart Claude Desktop.<br />
            <strong style={{ color: "#e4e4e7" }}>macOS</strong>{" — "}
            <code style={{ color: "#e4e4e7" }}>~/Library/Application Support/Claude/claude_desktop_config.json</code><br />
            <strong style={{ color: "#e4e4e7" }}>Windows</strong>{" — "}
            <code style={{ color: "#e4e4e7" }}>%APPDATA%\Claude\claude_desktop_config.json</code><br />
            <strong style={{ color: "#e4e4e7" }}>Linux</strong>{" — "}
            <code style={{ color: "#e4e4e7" }}>~/.config/Claude/claude_desktop_config.json</code>
          </p>
        </div>
      )}

      {tab === "cursor" && (
        <div>
          {renderBlock(jsonConfig, () => copy(jsonConfig), "Copy JSON")}
          <p style={footerStyle}>
            Add this to your Cursor MCP config file. {mergeHint} Save, then restart Cursor. For the file location and current format, see the{" "}
            <a href="https://docs.cursor.com/context/model-context-protocol" style={{ color: "#93c5fd", textDecoration: "underline" }}>
              Cursor MCP docs
            </a>.
          </p>
        </div>
      )}
    </div>
  );
};
