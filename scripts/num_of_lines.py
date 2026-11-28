import os
import statistics

LOC_EXT = {".java": "Java", ".cpp": "Cpp", ".py": "Python"}


def export_loc_macros(dataset_dir="..\\Dataset", tex_out_path="..\\Results\\charts\\6_Summary\\metrics_macros.tex", expected_files=300):
    """
    Snippet length (physical lines, including blank lines and comments) for all snippet files
    in dataset_dir. Writes overall and per-language macros: count, min, max, mean, median.
    """
    locs = {tag: [] for tag in LOC_EXT.values()}
    for root, _, files in os.walk(dataset_dir):
        for f in files:
            ext = os.path.splitext(f)[1].lower()
            if ext in LOC_EXT:
                with open(os.path.join(root, f), "r", encoding="utf-8", errors="ignore") as fh:
                    locs[LOC_EXT[ext]].append(len(fh.readlines()))

    all_locs = [x for v in locs.values() for x in v]
    if not all_locs:
        raise FileNotFoundError(f"No .java/.cpp/.py files found under {dataset_dir}")
    if len(all_locs) != expected_files:
        print(f"WARNING: found {len(all_locs)} snippet files, expected {expected_files}")

    def stats_for(prefix, values):
        return {
            f"{prefix}FileCount": str(len(values)),
            f"{prefix}Min": str(min(values)),
            f"{prefix}Max": str(max(values)),
            f"{prefix}Mean": f"{statistics.mean(values):.1f}",
            f"{prefix}MeanInt": f"{statistics.mean(values):.0f}",
            f"{prefix}Median": f"{statistics.median(values):.0f}",
        }

    out = stats_for("Loc", all_locs)
    for tag, values in locs.items():
        if values:
            out.update(stats_for(f"Loc{tag}", values))

    marker = "% === Snippet Length Macros (export_loc_macros) ==="
    lines = ["", marker] + [f"\\providecommand{{\\{k}}}{{}}\\renewcommand{{\\{k}}}{{{v}}}" for k, v in out.items()]
    existing = ""
    if os.path.exists(tex_out_path):
        with open(tex_out_path, "r", encoding="utf-8") as fh:
            existing = fh.read()
        if marker in existing:
            existing = existing.split(marker)[0].rstrip() + "\n"
    with open(tex_out_path, "w", encoding="utf-8") as fh:
        fh.write(existing + "\n".join(lines).strip() + "\n")
    print(f" - {tex_out_path} ({len(out)} LOC macros)")
    return out


if __name__ == "__main__":
    for k, v in export_loc_macros().items():
        print(k, v)