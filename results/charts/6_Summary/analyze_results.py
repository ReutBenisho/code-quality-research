# -*- coding: utf-8 -*-
"""
Master Unified Comparative Analysis Script for Master's Thesis
Evaluates AI Models & SonarQube against Metadata Ground Truth (Expert Reviewers)
Developed for Reut's Master's Thesis
Date: October 2026
"""

import os
import json
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')  # Headless mode for clean chart rendering
import matplotlib.pyplot as plt
import seaborn as sns
import re
from scipy import stats
from collections import Counter
import statistics

# Environment & Style Setup
sns.set_theme(style='whitegrid', palette='colorblind', font='DejaVu Sans')
plt.rcParams['font.size'] = 11
plt.rcParams['axes.titlesize'] = 13
plt.rcParams['axes.labelsize'] = 11
CHART_DPI = 200


def load_and_prepare_data(file_path='Results.json'):
    """
    Loads Results.json / Results.txt. Fails immediately if file is missing (No dummy data).
    Extracts Metadata Ground Truth directly without runtime averaging.
    """
    if not os.path.exists(file_path):
        alt = 'Results.txt' if file_path.endswith('.json') else 'Results.json'
        if os.path.exists(alt):
            file_path = alt
        else:
            raise FileNotFoundError(
                f"[{file_path}] not found in directory! Please ensure Results.json or Results.txt is placed in the execution folder."
            )

    with open(file_path, 'r', encoding='utf-8') as f:
        raw_data = json.load(f)

    records = []
    models = ['ChatGPT', 'Claude', 'Gemini', 'GithubCopilot', 'Sonarqube']

    for key, item in raw_data.items():
        meta = item.get('metadata', {})

        # Ground Truth directly from Metadata
        gt_read = pd.to_numeric(meta.get('readability_score'), errors='coerce')
        gt_und = pd.to_numeric(meta.get('understandability_score'), errors='coerce')
        gt_maint = pd.to_numeric(meta.get('maintainability_score'), errors='coerce')
        gt_overall = pd.to_numeric(meta.get('overall_quality_score'), errors='coerce')
        if np.isnan(gt_overall) and not np.isnan(gt_read):
            gt_overall = np.mean([gt_read, gt_und, gt_maint])

        gt_sec = str(meta.get('security_classification', '')).strip().lower()
        gt_is_vulnerable = gt_sec in ['vulnerable', 'true', '1']

        gt_func = str(meta.get('functional_classification', '')).strip().lower()
        gt_is_buggy = gt_func in ['buggy', 'partially correct', 'code smell/bug', 'bug']
        gt_func_strict_buggy = (gt_func == 'buggy')

        cognitive_complexity = pd.to_numeric(meta.get('cognitive_complexity', 5), errors='coerce')

        row_base = {
            'snippet_id': key,
            'global_id': meta.get('id'),
            'language': str(meta.get('language', '')).lower(),
            'origin': meta.get('origin'),
            'gt_read': gt_read,
            'gt_und': gt_und,
            'gt_maint': gt_maint,
            'gt_overall': gt_overall,
            'gt_is_vulnerable': gt_is_vulnerable,
            'gt_is_buggy': gt_is_buggy,
            'gt_func_strict_buggy': gt_func_strict_buggy,
            'cognitive_complexity': cognitive_complexity
        }

        for m in models:
            m_data = item.get(m, {})
            row = row_base.copy()
            row['model'] = m
            row['readability'] = pd.to_numeric(m_data.get('readability_score'), errors='coerce')
            row['understandability'] = pd.to_numeric(m_data.get('understandability_score'), errors='coerce')
            row['maintainability'] = pd.to_numeric(m_data.get('maintainability_score'), errors='coerce')
            row['overall_quality'] = np.mean([row['readability'], row['understandability'], row['maintainability']]) if not np.isnan(row['readability']) else np.nan

            row['func_class'] = str(m_data.get('functional_classification', '')).strip().lower()
            row['sec_class'] = str(m_data.get('security_classification', '')).strip().lower()
            row['reasoning'] = str(m_data.get('reasoning', ''))
            row['reasoning_len'] = len(row['reasoning'])
            row['reasoning_words'] = len(row['reasoning'].split())

            # Errors against Metadata GT
            row['maint_err'] = abs(row['maintainability'] - gt_maint) if not np.isnan(row['maintainability']) else np.nan
            row['read_err'] = abs(row['readability'] - gt_read) if not np.isnan(row['readability']) else np.nan
            row['und_err'] = abs(row['understandability'] - gt_und) if not np.isnan(row['understandability']) else np.nan
            row['overall_err'] = abs(row['overall_quality'] - gt_overall) if not np.isnan(row['overall_quality']) else np.nan

            # Vulnerability / Bug classification harmonization
            if m.lower() == 'sonarqube':
                try:
                    sec_val = float(row['sec_class'])
                    is_vuln = sec_val < 100.0
                except ValueError:
                    is_vuln = row['sec_class'] == 'vulnerable'
                is_buggy = row['func_class'] in ['code smell/bug', 'bug', 'buggy']
            else:
                is_vuln = row['sec_class'] == 'vulnerable'
                is_buggy = row['func_class'] in ['buggy', 'partially correct']

            row['is_vulnerable'] = is_vuln
            row['is_buggy'] = is_buggy
            row['pred_func_strict_buggy'] = (row['func_class'] != 'clean') if m.lower() == 'sonarqube' else (row['func_class'] == 'buggy')

            row['sec_correct'] = (is_vuln == gt_is_vulnerable)
            row['func_correct'] = (is_buggy == gt_is_buggy)
            row['is_overall_correct'] = row['sec_correct'] and row['func_correct']

            records.append(row)

    return pd.DataFrame(records)

def plot_maintainability_mae_by_language(df, output_dir='./output_charts'):
    """Figure for the Maintainability MAE by model and language (book file: 01_mae_by_model.png)."""
    os.makedirs(output_dir, exist_ok=True)

    model_order = ['ChatGPT', 'Gemini', 'Claude', 'GithubCopilot', 'Sonarqube']
    display_names = {'ChatGPT': 'ChatGPT', 'Gemini': 'Gemini', 'Claude': 'Claude',
                     'GithubCopilot': 'GitHub Copilot', 'Sonarqube': 'SonarQube Cloud'}
    lang_order = ['cpp', 'java', 'python']
    lang_labels = {'cpp': 'C++', 'java': 'Java', 'python': 'Python'}
    lang_colors = {'cpp': '#0072B2', 'java': '#E69F00', 'python': '#009E73'}

    plot_df = df[df['model'].isin(model_order)]

    plt.figure(figsize=(10, 6))
    ax = sns.barplot(
        data=plot_df, x='model', y='maint_err', hue='language',
        order=model_order, hue_order=lang_order,
        palette=lang_colors, errorbar=None
    )
    ax.set_xticks(range(len(model_order)))
    ax.set_xticklabels([display_names[m] for m in model_order])
    ax.set_title("Maintainability MAE by Model and Programming Language",
                 fontsize=13, fontweight='bold', pad=15)
    ax.set_xlabel("Analysis Tool / AI Engine", fontweight='bold')
    ax.set_ylabel("Maintainability MAE vs GT (Points)", fontweight='bold')

    max_val = plot_df.groupby(['model', 'language'])['maint_err'].mean().max()
    ax.set_ylim(0, max_val * 1.15)

    for c in ax.containers:
        ax.bar_label(c, fmt='%.1f', fontsize=8, fontweight='bold', padding=3)

    handles, labels = ax.get_legend_handles_labels()
    ax.legend(handles, [lang_labels[l] for l in labels], title='Language',
              loc='upper center', bbox_to_anchor=(0.5, -0.12), ncol=3, frameon=False)

    sns.despine()
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, '01_mae_by_model.png'),
                dpi=CHART_DPI, bbox_inches='tight')
    plt.close()

def generate_all_visualizations(df, output_dir='./output_charts'):
    os.makedirs(output_dir, exist_ok=True)
    print(f"Generating all analytical thesis charts and saving to: {output_dir}")

    ai_df = df[df['model'].str.lower() != 'sonarqube']

    plot_maintainability_mae_by_language(df, output_dir)
    
    # ----------------------------------------------------
    # Chart 1: Mean Absolute Error (MAE) vs Metadata GT
    # ----------------------------------------------------
    plt.figure(figsize=(10, 6))
    mae_df = df.groupby('model')['overall_err'].mean().reset_index().sort_values(by='overall_err')
    ax = sns.barplot(data=mae_df, x='model', y='overall_err', hue='model', palette='Blues_r', legend=False)
    ax.set_title("Mean Absolute Error (MAE) of Overall Quality vs. Metadata Ground Truth", fontsize=13, fontweight='bold', pad=15)
    ax.set_xlabel("Analysis Tool / AI Engine", fontweight='bold')
    ax.set_ylabel("Mean Absolute Error (Points Deviation from GT)", fontweight='bold')
    for c in ax.containers:
        ax.bar_label(c, fmt='%.2f pts', fontweight='bold', padding=3)
    sns.despine()
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, '01_mae_vs_ground_truth.png'), dpi=CHART_DPI, bbox_inches='tight')
    plt.close()

    # ----------------------------------------------------
    # Chart 2: Classification F1-Scores vs Metadata GT
    # ----------------------------------------------------
    plt.figure(figsize=(10, 6))
    f1_rows = []
    for model in df['model'].unique():
        sub = df[df['model'] == model]
        tp_sec = ((sub['is_vulnerable'] == True) & (sub['gt_is_vulnerable'] == True)).sum()
        fp_sec = ((sub['is_vulnerable'] == True) & (sub['gt_is_vulnerable'] == False)).sum()
        fn_sec = ((sub['is_vulnerable'] == False) & (sub['gt_is_vulnerable'] == True)).sum()
        prec_sec = tp_sec / (tp_sec + fp_sec) if (tp_sec + fp_sec) > 0 else 0
        rec_sec = tp_sec / (tp_sec + fn_sec) if (tp_sec + fn_sec) > 0 else 0
        f1_sec = 2 * (prec_sec * rec_sec) / (prec_sec + rec_sec) if (prec_sec + rec_sec) > 0 else 0

        tp_func = ((sub['is_buggy'] == True) & (sub['gt_is_buggy'] == True)).sum()
        fp_func = ((sub['is_buggy'] == True) & (sub['gt_is_buggy'] == False)).sum()
        fn_func = ((sub['is_buggy'] == False) & (sub['gt_is_buggy'] == True)).sum()
        prec_func = tp_func / (tp_func + fp_func) if (tp_func + fp_func) > 0 else 0
        rec_func = tp_func / (tp_func + fn_func) if (tp_func + fn_func) > 0 else 0
        f1_func = 2 * (prec_func * rec_func) / (prec_func + rec_func) if (prec_func + rec_func) > 0 else 0

        f1_rows.append({'model': model, 'Metric': 'Security (Vulnerabilities)', 'F1_Score': f1_sec * 100})
        f1_rows.append({'model': model, 'Metric': 'Functional (Bugs)', 'F1_Score': f1_func * 100})

    f1_df = pd.DataFrame(f1_rows)
    ax = sns.barplot(data=f1_df, x='model', y='F1_Score', hue='Metric', palette='Set2')
    ax.set_title("F1-Score for Defect & Vulnerability Classification against Metadata GT", fontsize=13, fontweight='bold', pad=15)
    ax.set_xlabel("Analysis Tool / AI Engine", fontweight='bold')
    ax.set_ylabel("F1 Score (%)", fontweight='bold')
    ax.set_ylim(0, 110)
    for c in ax.containers:
        ax.bar_label(c, fmt='%.1f%%', fontweight='bold', padding=3)
    sns.despine()
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, '02_f1_score_classification.png'), dpi=CHART_DPI, bbox_inches='tight')
    plt.close()

    # ----------------------------------------------------
    # Chart 3: SonarQube False Negatives on Vulnerable Code
    # ----------------------------------------------------
    plt.figure(figsize=(10, 6))
    vuln_gt_df = df[df['gt_is_vulnerable'] == True]
    fn_rates = (1 - vuln_gt_df.groupby('model')['is_vulnerable'].mean()) * 100
    fn_df = fn_rates.reset_index().rename(columns={'is_vulnerable': 'False_Negative_Rate'}).sort_values(by='False_Negative_Rate', ascending=False)

    ax = sns.barplot(data=fn_df, x='model', y='False_Negative_Rate', hue='model', palette='Oranges_r', legend=False)
    ax.set_title("False Negative Rate (% Missed Vulnerabilities on Vulnerable Ground Truth)", fontsize=13, fontweight='bold', pad=15)
    ax.set_xlabel("Analysis Tool / AI Engine", fontweight='bold')
    ax.set_ylabel("False Negative Rate (%)", fontweight='bold')
    ax.set_ylim(0, 100)
    for c in ax.containers:
        ax.bar_label(c, fmt='%.1f%%', fontweight='bold', padding=3)
    sns.despine()
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, '03_sonarqube_false_negatives.png'), dpi=CHART_DPI, bbox_inches='tight')
    plt.close()

    # ----------------------------------------------------
    # Chart 4: Language Error Sensitivity (MAE per Language)
    # ----------------------------------------------------
    plt.figure(figsize=(10, 6))
    model_colors = {
        'Claude': '#D97757',
        'ChatGPT': '#10A37F',
        'Gemini': '#1A73E8',
        'GithubCopilot': '#24292E',
        'Sonarqube': '#4E9BCD'
    }

    lang_order  = ['cpp', 'java', 'python']
    model_order = ['ChatGPT', 'Gemini', 'Claude', 'GithubCopilot', 'Sonarqube']
    display_names = {'ChatGPT': 'ChatGPT', 'Gemini': 'Gemini', 'Claude': 'Claude',
                    'GithubCopilot': 'GitHub Copilot', 'Sonarqube': 'SonarQube Cloud'}

    ax = sns.barplot(
        data=df, x='language', y='overall_err', hue='model',
        order=lang_order, hue_order=model_order,
        errorbar=None, palette=model_colors
    )
    ax.set_xticks(range(len(lang_order)))
    ax.set_xticklabels(['C++', 'Java', 'Python'])

    handles, labels = ax.get_legend_handles_labels()
    ax.legend(handles, [display_names[l] for l in labels], title='Model',
            loc='upper center', bbox_to_anchor=(0.5, -0.12), ncol=5, frameon=False)

    ax.set_title("Language Sensitivity: Overall MAE vs GT Across Programming Languages", fontsize=13, fontweight='bold', pad=15)
    ax.set_xlabel("Programming Language", fontweight='bold')
    ax.set_ylabel("Mean Absolute Error vs GT (Points)", fontweight='bold')

    max_val = df.groupby(['language', 'model'])['overall_err'].mean().max()
    ax.set_ylim(0, max_val * 1.15)

    for c in ax.containers:
        ax.bar_label(c, fmt='%.1f', fontsize=8, fontweight='bold', padding=3)

    sns.despine()
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, '04_language_error_sensitivity.png'), dpi=CHART_DPI, bbox_inches='tight')
    plt.close()

    # ----------------------------------------------------
    # Chart 5: Spearman Correlation Matrix (Maintainability: Metadata GT & Tools)
    # ----------------------------------------------------
    plt.figure(figsize=(9, 8))
    piv_all = df.pivot(index='snippet_id', columns='model', values='maintainability')
    gt_scores = df.groupby('snippet_id')['gt_maint'].first()
    piv_all['GT'] = gt_scores

    desired_order = ['GT', 'ChatGPT', 'Claude', 'Gemini', 'GithubCopilot', 'Sonarqube']
    actual_cols = [c for c in desired_order if c in piv_all.columns]
    piv_ordered = piv_all[actual_cols]

    corr_matrix = piv_ordered.corr(method='spearman')
    ax = sns.heatmap(
        corr_matrix,
        annot=True,
        fmt='.3f',
        cmap='RdBu',
        center=0,
        vmin=-1.0,
        vmax=1.0,
        square=True,
        linewidths=1,
        cbar_kws={"shrink": .8}
    )
    ax.set_title("Spearman Correlation Matrix: Maintainability (GT vs. AI Models & SonarQube)", fontsize=13, fontweight='bold', pad=15)
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, '05_inter_ai_correlation.png'), dpi=CHART_DPI, bbox_inches='tight')
    plt.close()

    # ----------------------------------------------------
    # Chart 6: Disagreement Range Spread Across Languages
    # ----------------------------------------------------
    plt.figure(figsize=(10, 6))
    pivot_lang = ai_df.pivot_table(index=['snippet_id', 'language'], columns='model', values='overall_quality', aggfunc='mean')
    pivot_lang['disagreement_range'] = pivot_lang.max(axis=1) - pivot_lang.min(axis=1)
    pivot_lang = pivot_lang.reset_index()

    ax = sns.boxplot(data=pivot_lang, x='language', y='disagreement_range', hue='language', palette='Purples', legend=False)
    ax.set_title("Model Disagreement Range (Max - Min Quality Spread) per Language", fontsize=13, fontweight='bold', pad=15)
    ax.set_xlabel("Programming Language", fontweight='bold')
    ax.set_ylabel("Score Spread Among AI Engines", fontweight='bold')
    sns.despine()
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, '06_disagreement_spread_per_language.png'), dpi=CHART_DPI, bbox_inches='tight')
    plt.close()

    # ----------------------------------------------------
    # Chart 7: ChatGPT vs. GitHub Copilot Alignment
    # ----------------------------------------------------
    plt.figure(figsize=(8, 8))
    gpt_copilot = ai_df[ai_df['model'].isin(['ChatGPT', 'GithubCopilot'])]
    pivot_pair = gpt_copilot.pivot_table(index='snippet_id', columns='model', values='overall_quality', aggfunc='mean').dropna()

    ax = sns.regplot(data=pivot_pair, x='ChatGPT', y='GithubCopilot', ci=None,
                 scatter_kws={'alpha': 0.6, 'color': '#2b5c8f'}, line_kws={'color': '#e74c3c', 'linewidth': 2})
    ax.set_title("ChatGPT vs. GitHub Copilot Quality Score Alignment", fontsize=13, fontweight='bold', pad=15)
    ax.set_xlabel("ChatGPT Overall Quality Score", fontweight='bold')
    ax.set_ylabel("GitHub Copilot Overall Quality Score", fontweight='bold')
    sns.despine()
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, '07_chatgpt_vs_copilot.png'), dpi=CHART_DPI, bbox_inches='tight')
    plt.close()

    # ----------------------------------------------------
    # Chart 8: Cognitive Complexity vs Detection Accuracy
    # ----------------------------------------------------
    plt.figure(figsize=(10, 6))
    df['complexity_bucket'] = pd.cut(df['cognitive_complexity'], bins=[-1, 3, 8, 100], labels=['Low (0-3)', 'Medium (4-8)', 'High (9+)'])
    comp_acc = df.groupby(['complexity_bucket', 'model'], observed=False)['is_overall_correct'].mean() * 100
    comp_acc = comp_acc.reset_index()

    ax = sns.barplot(data=comp_acc, x='complexity_bucket', y='is_overall_correct', hue='model', palette='tab10')
    ax.set_title("Evaluation Accuracy vs. Code Cognitive Complexity Buckets", fontsize=13, fontweight='bold', pad=15)
    ax.set_xlabel("Cognitive Complexity Bucket", fontweight='bold')
    ax.set_ylabel("Overall Accuracy vs Metadata GT (%)", fontweight='bold')
    ax.set_ylim(0, 110)
    for c in ax.containers:
        ax.bar_label(c, fmt='%.0f%%', fontsize=7, padding=2)
    sns.despine()
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, '08_complexity_vs_accuracy.png'), dpi=CHART_DPI, bbox_inches='tight')
    plt.close()

    # ----------------------------------------------------
    # Chart 9: Reasoning Length vs. Error / Hallucination
    # ----------------------------------------------------
    plt.figure(figsize=(10, 6))
    ai_df_labeled = ai_df.copy()
    ai_df_labeled['Evaluation_Result'] = np.where(ai_df_labeled['is_overall_correct'], 'Correct Evaluation', 'Error / Hallucination')

    ax = sns.boxplot(data=ai_df_labeled, x='model', y='reasoning_len', hue='Evaluation_Result', palette=['#2ecc71', '#e74c3c'])
    ax.set_title("AI Reasoning Character Length: Correct vs. Incorrect Evaluations", fontsize=13, fontweight='bold', pad=15)
    ax.set_xlabel("AI Engine", fontweight='bold')
    ax.set_ylabel("Reasoning Explanation Length (Characters)", fontweight='bold')
    sns.despine()
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, '09_reasoning_vs_hallucination.png'), dpi=CHART_DPI, bbox_inches='tight')
    plt.close()

    print("All 9 master analytical charts generated successfully!")


def _binary_metrics_from_counts(tp: int, fp: int, tn: int, fn: int) -> dict:
    tot = tp + fp + tn + fn
    acc = (tp + tn) / tot * 100.0 if tot > 0 else np.nan
    prec = tp / (tp + fp) * 100.0 if (tp + fp) > 0 else np.nan
    rec = tp / (tp + fn) * 100.0 if (tp + fn) > 0 else np.nan
    if pd.notna(prec) and pd.notna(rec) and (prec + rec) > 0:
        f1 = 2.0 * prec * rec / (prec + rec)
    else:
        f1 = 0.0 if (pd.notna(prec) and pd.notna(rec)) else np.nan
    return {
        "TP": int(tp),
        "FP": int(fp),
        "TN": int(tn),
        "FN": int(fn),
        "Accuracy_pct": round(float(acc), 2) if pd.notna(acc) else np.nan,
        "Precision_pct": round(float(prec), 2) if pd.notna(prec) else np.nan,
        "Recall_pct": round(float(rec), 2) if pd.notna(rec) else np.nan,
        "F1_pct": round(float(f1), 2) if pd.notna(f1) else np.nan,
        "_raw_rec": float(rec) if pd.notna(rec) else np.nan,
    }


def _compute_classification_rows(sub_df: pd.DataFrame, models: list[str], extra_cols: dict | None = None) -> list[dict]:
    rows = []
    n_snippets = sub_df["snippet_id"].nunique()
    for m in models:
        m_sub = sub_df[sub_df["model"] == m]

        gt_sec = m_sub["gt_is_vulnerable"] == True
        pred_sec = m_sub["is_vulnerable"] == True
        tp_s = int((gt_sec & pred_sec).sum())
        fp_s = int((~gt_sec & pred_sec).sum())
        tn_s = int((~gt_sec & ~pred_sec).sum())
        fn_s = int((gt_sec & ~pred_sec).sum())

        gt_fb = m_sub["gt_func_strict_buggy"] == True
        pred_fb = m_sub["pred_func_strict_buggy"] == True
        tp_fb = int((gt_fb & pred_fb).sum())
        fp_fb = int((~gt_fb & pred_fb).sum())
        tn_fb = int((~gt_fb & ~pred_fb).sum())
        fn_fb = int((gt_fb & ~pred_fb).sum())

        gt_fa = m_sub["gt_is_buggy"] == True
        pred_fa = m_sub["is_buggy"] == True
        tp_fa = int((gt_fa & pred_fa).sum())
        fp_fa = int((~gt_fa & pred_fa).sum())
        tn_fa = int((~gt_fa & ~pred_fa).sum())
        fn_fa = int((gt_fa & ~pred_fa).sum())

        sec_m = _binary_metrics_from_counts(tp_s, fp_s, tn_s, fn_s)
        fb_m = _binary_metrics_from_counts(tp_fb, fp_fb, tn_fb, fn_fb)
        fa_m = _binary_metrics_from_counts(tp_fa, fp_fa, tn_fa, fn_fa)

        raw_recs = [x for x in (sec_m["_raw_rec"], fb_m["_raw_rec"]) if pd.notna(x)]
        macro_rec_bug = float(np.mean(raw_recs)) if raw_recs else np.nan

        denom_pooled = (tp_s + fn_s) + (tp_fb + fn_fb)
        pooled_rec_bug = ((tp_s + tp_fb) / denom_pooled * 100.0) if denom_pooled > 0 else np.nan

        row = {}
        if extra_cols:
            row.update(extra_cols)
        row.update({
            "Model": m,
            "N_Snippets": int(n_snippets),
            "Sec_TP": sec_m["TP"], "Sec_FP": sec_m["FP"], "Sec_TN": sec_m["TN"], "Sec_FN": sec_m["FN"],
            "Sec_Acc_pct": sec_m["Accuracy_pct"],
            "Sec_Prec_pct": sec_m["Precision_pct"],
            "Sec_Rec_pct": sec_m["Recall_pct"],
            "Sec_F1_pct": sec_m["F1_pct"],
            "FuncBug_TP": fb_m["TP"], "FuncBug_FP": fb_m["FP"], "FuncBug_TN": fb_m["TN"], "FuncBug_FN": fb_m["FN"],
            "FuncBug_Acc_pct": fb_m["Accuracy_pct"],
            "FuncBug_Prec_pct": fb_m["Precision_pct"],
            "FuncBug_Rec_pct": fb_m["Recall_pct"],
            "FuncBug_F1_pct": fb_m["F1_pct"],
            "MacroRec_Sec_FuncBug_pct": round(macro_rec_bug, 2) if pd.notna(macro_rec_bug) else np.nan,
            "PooledRec_Sec_FuncBug_pct": round(pooled_rec_bug, 2) if pd.notna(pooled_rec_bug) else np.nan,
            "FuncAny_TP": fa_m["TP"], "FuncAny_FP": fa_m["FP"], "FuncAny_TN": fa_m["TN"], "FuncAny_FN": fa_m["FN"],
            "FuncAny_Acc_pct": fa_m["Accuracy_pct"],
            "FuncAny_Prec_pct": fa_m["Precision_pct"],
            "FuncAny_Rec_pct": fa_m["Recall_pct"],
            "FuncAny_F1_pct": fa_m["F1_pct"],
        })
        rows.append(row)
    return rows


METRIC_FULL_LABELS = {
    "N_Snippets": "Number of Snippets",
    "Sec_TP": "Security - True Positives",
    "Sec_FP": "Security - False Positives",
    "Sec_TN": "Security - True Negatives",
    "Sec_FN": "Security - False Negatives",
    "Sec_Acc_pct": "Security - Accuracy (%)",
    "Sec_Prec_pct": "Security - Precision (%)",
    "Sec_Rec_pct": "Security - Recall (%)",
    "Sec_F1_pct": "Security - F1 Score (%)",
    "FuncBug_TP": "Functional (Buggy Only) - True Positives",
    "FuncBug_FP": "Functional (Buggy Only) - False Positives",
    "FuncBug_TN": "Functional (Buggy Only) - True Negatives",
    "FuncBug_FN": "Functional (Buggy Only) - False Negatives",
    "FuncBug_Acc_pct": "Functional (Buggy Only) - Accuracy (%)",
    "FuncBug_Prec_pct": "Functional (Buggy Only) - Precision (%)",
    "FuncBug_Rec_pct": "Functional (Buggy Only) - Recall (%)",
    "FuncBug_F1_pct": "Functional (Buggy Only) - F1 Score (%)",
    "MacroRec_Sec_FuncBug_pct": "Macro Average Recall (Security & Buggy Only) (%)",
    "PooledRec_Sec_FuncBug_pct": "Pooled Recall (Security & Buggy Only) (%)",
    "FuncAny_TP": "Functional (Buggy + Partially Correct) - True Positives",
    "FuncAny_FP": "Functional (Buggy + Partially Correct) - False Positives",
    "FuncAny_TN": "Functional (Buggy + Partially Correct) - True Negatives",
    "FuncAny_FN": "Functional (Buggy + Partially Correct) - False Negatives",
    "FuncAny_Acc_pct": "Functional (Buggy + Partially Correct) - Accuracy (%)",
    "FuncAny_Prec_pct": "Functional (Buggy + Partially Correct) - Precision (%)",
    "FuncAny_Rec_pct": "Functional (Buggy + Partially Correct) - Recall (%)",
    "FuncAny_F1_pct": "Functional (Buggy + Partially Correct) - F1 Score (%)",
}

def _to_camel_alpha(text: str) -> str:
    """Converts text to alphabetic-only CamelCase safe for LaTeX \\newcommand."""
    words = re.findall(r"[A-Za-z]+", text)
    return "".join(w.capitalize() for w in words)


def export_language_overall_and_macros(
    df: pd.DataFrame,
    by_lang_df: pd.DataFrame,
    output_dir: str = "./output_charts",
    tex_out_path: str = "./output_charts/thesis_metrics_macros.tex",
):
    """
    Exports a per-language overall summary CSV (GT counts + mean metrics across engines)
    and appends per-language (overall & per-model) LaTeX macros to thesis_metrics_macros.tex.
    """
    os.makedirs(output_dir, exist_ok=True)

    # 1. Per-language Ground Truth counts (one row per snippet)
    snip_gt = df.drop_duplicates(subset=["snippet_id"]).copy()
    gt_lang = (
        snip_gt.groupby("language", dropna=False)
        .agg(
            N_Snippets=("snippet_id", "nunique"),
            GT_Sec_Vulnerable=("gt_is_vulnerable", "sum"),
            GT_Sec_Safe=("gt_is_vulnerable", lambda s: int((~s).sum())),
            GT_FuncBug_Count=("gt_func_strict_buggy", "sum"),
            GT_FuncAny_Count=("gt_is_buggy", "sum"),
        )
        .reset_index()
        .rename(columns={"language": "Language"})
    )

    # 2. Mean metrics across all engines per language
    numeric_cols = [
        c for c in by_lang_df.columns
        if c not in ("Language", "Model", "N_Snippets") and pd.api.types.is_numeric_dtype(by_lang_df[c])
    ]
    mean_all_lang = by_lang_df.groupby("Language", dropna=False)[numeric_cols].mean().round(2).reset_index()
    mean_all_lang.columns = [
        "Language" if c == "Language" else f"AllEnginesMean_{c}" for c in mean_all_lang.columns
    ]

    # 3. Mean metrics across AI models only (excluding SonarQube) per language
    ai_lang_df = by_lang_df[by_lang_df["Model"].str.lower() != "sonarqube"]
    mean_ai_lang = ai_lang_df.groupby("Language", dropna=False)[numeric_cols].mean().round(2).reset_index()
    mean_ai_lang.columns = [
        "Language" if c == "Language" else f"AIMean_{c}" for c in mean_ai_lang.columns
    ]

    lang_summary_df = gt_lang.merge(mean_all_lang, on="Language", how="left").merge(mean_ai_lang, on="Language", how="left")
    lang_summary_path = os.path.join(output_dir, "language_overall_summary.csv")
    lang_summary_df.to_csv(lang_summary_path, index=False)
    print(f" - {lang_summary_path}")

    # 4. Append per-language macros (overall & per-model) to thesis_metrics_macros.tex
    macro_lines = ["", "% === Per-Language Overall (GT & Mean Across Engines) Macros ==="]
    for _, r in lang_summary_df.iterrows():
        lang_tag = _to_camel_alpha(r["Language"])
        for col in ["N_Snippets", "GT_Sec_Vulnerable", "GT_Sec_Safe", "GT_FuncBug_Count", "GT_FuncAny_Count"]:
            if pd.notna(r[col]):
                macro_lines.append(f"\\newcommand{{\\{lang_tag}{_to_camel_alpha(col)}}}{{{int(round(float(r[col])))}}}")
        for col in [c for c in lang_summary_df.columns if c.endswith("_pct")]:
            if pd.notna(r[col]):
                macro_lines.append(f"\\newcommand{{\\{lang_tag}{_to_camel_alpha(col)}}}{{{float(r[col]):.2f}\\%}}")

    macro_lines.append("")
    macro_lines.append("% === Per-Language Per-Engine Macros ===")
    for _, r in by_lang_df.iterrows():
        m = str(r["Model"])
        m_camel = m[0].lower() + m[1:]
        lang_tag = _to_camel_alpha(r["Language"])
        for col in ["Sec_TP", "Sec_FP", "Sec_TN", "Sec_FN", "FuncBug_TP", "FuncBug_FP", "FuncBug_TN", "FuncBug_FN", "FuncAny_TP", "FuncAny_FP", "FuncAny_TN", "FuncAny_FN"]:
            if col in r and pd.notna(r[col]):
                macro_lines.append(f"\\newcommand{{\\{m_camel}{lang_tag}{_to_camel_alpha(col)}}}{{{int(round(float(r[col])))}}}")
        for col in [c for c in by_lang_df.columns if c.endswith("_pct")]:
            if pd.notna(r[col]):
                macro_lines.append(f"\\newcommand{{\\{m_camel}{lang_tag}{_to_camel_alpha(col)}}}{{{float(r[col]):.2f}\\%}}")

    if os.path.exists(tex_out_path):
        with open(tex_out_path, "r", encoding="utf-8") as f:
            existing = f.read()
        marker = "% === Per-Language Overall"
        if marker in existing:
            existing = existing.split(marker)[0].rstrip() + "\n"
        with open(tex_out_path, "w", encoding="utf-8") as f:
            f.write(existing + "\n".join(macro_lines).strip() + "\n")
        print(f" - Updated {tex_out_path} with per-language macros")

    return lang_summary_df

def export_latex_macros_from_transposed_csv(
    transposed_csv_path: str = "./output_charts/full_classification_matrices_overall_transposed.csv",
    tex_out_path: str = "./output_charts/thesis_metrics_macros.tex",
) -> str:
    """
    Reads the transposed classification CSV and generates a LaTeX macro file
    so metrics can be referenced consistently across Overleaf without manual entry.
    """
    df_t = pd.read_csv(transposed_csv_path)
    model_cols = [c for c in df_t.columns if c != "Metric"]

    lines = [
        "% Auto-generated LaTeX metric commands for Overleaf",
        "% Source: full_classification_matrices_overall_transposed.csv",
        "",
    ]

    for _, row in df_t.iterrows():
        metric_label = str(row["Metric"])
        is_pct = "(%)" in metric_label
        is_count = any(k in metric_label for k in ("Positives", "Negatives", "Snippets"))

        clean_metric = metric_label.replace("(%)", "").strip()
        metric_camel = _to_camel_alpha(clean_metric)
        suffix = "Pct" if is_pct else ""

        for m in model_cols:
            model_camel = m[0].lower() + m[1:]
            val = row[m]
            if pd.isna(val):
                formatted = "N/A"
            elif is_count:
                formatted = f"{int(round(float(val)))}"
            elif is_pct:
                formatted = f"{float(val):.2f}\\%"
            else:
                formatted = f"{float(val):.2f}"

            cmd_name = f"\\{model_camel}{metric_camel}{suffix}"
            lines.append(f"\\newcommand{{{cmd_name}}}{{{formatted}}}")
        lines.append("")
# Extra derived security macros (Total Vulnerable & FNR) from transposed CSV
    lines.append("% Derived Security Total Vulnerable & False Negative Rate (FNR)")
    for m in model_cols:
        model_camel = m[0].lower() + m[1:]
        tp_val = row_val = df_t.set_index("Metric")[m].get("Security - True Positives")
        fn_val = df_t.set_index("Metric")[m].get("Security - False Negatives")
        if pd.notna(tp_val) and pd.notna(fn_val):
            tp_int, fn_int = int(round(float(tp_val))), int(round(float(fn_val)))
            tot_vuln = tp_int + fn_int
            fnr_pct = (fn_int / tot_vuln * 100.0) if tot_vuln > 0 else 0.0
            lines.append(f"\\newcommand{{\\{model_camel}SecurityTotalVulnerable}}{{{tot_vuln}}}")
            lines.append(f"\\newcommand{{\\{model_camel}SecurityFnrPct}}{{{fnr_pct:.2f}\\%}}")
    lines.append("")

    # Per-language security accuracy macros (if by_language CSV exists)
    by_lang_csv_path = os.path.join(os.path.dirname(transposed_csv_path), "full_classification_matrices_by_language.csv")
    if os.path.exists(by_lang_csv_path):
        df_lang = pd.read_csv(by_lang_csv_path)
        lines.append("% Per-language Security Accuracy (%)")
        for _, r in df_lang.iterrows():
            m = str(r["Model"])
            model_camel = m[0].lower() + m[1:]
            lang_cap = str(r["Language"]).strip().capitalize()
            acc_val = r.get("Sec_Acc_pct")
            if pd.notna(acc_val) and lang_cap:
                lines.append(f"\\newcommand{{\\{model_camel}{lang_cap}SecurityAccuracyPct}}{{{float(acc_val):.2f}\\%}}")
        lines.append("")

    # Extra derived security macros (Total Safe, Total Vulnerable, Predicted Safe, FNR)
    lines.append("% Derived Security Counts & False Negative Rate (FNR)")
    metric_series = df_t.set_index("Metric")
    for m in model_cols:
        model_camel = m[0].lower() + m[1:]
        tp_val = metric_series[m].get("Security - True Positives")
        fp_val = metric_series[m].get("Security - False Positives")
        tn_val = metric_series[m].get("Security - True Negatives")
        fn_val = metric_series[m].get("Security - False Negatives")
        if all(pd.notna(x) for x in (tp_val, fp_val, tn_val, fn_val)):
            tp_int = int(round(float(tp_val)))
            fp_int = int(round(float(fp_val)))
            tn_int = int(round(float(tn_val)))
            fn_int = int(round(float(fn_val)))
            tot_safe = tn_int + fp_int
            tot_vuln = tp_int + fn_int
            pred_safe = tn_int + fn_int
            fnr_pct = (fn_int / tot_vuln * 100.0) if tot_vuln > 0 else 0.0
            lines.append(f"\\newcommand{{\\{model_camel}SecurityTotalSafe}}{{{tot_safe}}}")
            lines.append(f"\\newcommand{{\\{model_camel}SecurityTotalVulnerable}}{{{tot_vuln}}}")
            lines.append(f"\\newcommand{{\\{model_camel}SecurityPredictedSafeCount}}{{{pred_safe}}}")
            lines.append(f"\\newcommand{{\\{model_camel}SecurityFnrPct}}{{{fnr_pct:.2f}\\%}}")
    lines.append("")

    n_snip_val = metric_series[m].get("Number of Snippets")
    if pd.notna(n_snip_val):
        n_snip_int = int(round(float(n_snip_val)))
        lines.append(f"\\newcommand{{\\{model_camel}SecurityNumberOfSnippets}}{{{n_snip_int}}}")

    tex_content = "\n".join(lines).strip() + "\n"
    with open(tex_out_path, "w", encoding="utf-8") as f:
        f.write(tex_content)

    print(f" - {tex_out_path}")
    return tex_content

def export_transposed_overall_matrix(overall_df: pd.DataFrame, output_dir: str = "./output_charts") -> pd.DataFrame:
    """
    Transposes the overall classification matrix so models are columns and full metric names are rows.
    """
    os.makedirs(output_dir, exist_ok=True)
    indexed = overall_df.set_index("Model")
    transposed = indexed.T
    transposed.index = [METRIC_FULL_LABELS.get(col_name, col_name) for col_name in transposed.index]
    transposed.index.name = "Metric"
    transposed_df = transposed.reset_index()

    out_path = os.path.join(output_dir, "full_classification_matrices_overall_transposed.csv")
    transposed_df.to_csv(out_path, index=False)
    print(f" - {out_path}")
    export_latex_macros_from_transposed_csv(transposed_csv_path=out_path, tex_out_path=os.path.join(output_dir, "metrics_macros.tex"))
    return transposed_df

def export_classification_matrices(df: pd.DataFrame, output_dir: str = "./output_charts"):
    """
    Exports overall, per-language, macro-across-languages, and ChatGPT audit CSV tables
    directly from the prepared analysis DataFrame.
    """
    os.makedirs(output_dir, exist_ok=True)
    models = ["ChatGPT", "Claude", "Gemini", "GithubCopilot", "Sonarqube"]

    work_df = df.copy()
    if "gt_func_strict_buggy" not in work_df.columns:
        work_df["gt_func_strict_buggy"] = False
    if "pred_func_strict_buggy" not in work_df.columns:
        work_df["pred_func_strict_buggy"] = np.where(
            work_df["model"].str.lower() == "sonarqube",
            work_df["func_class"] != "clean",
            work_df["func_class"] == "buggy",
        )

    overall_df = pd.DataFrame(_compute_classification_rows(work_df, models))
    overall_path = os.path.join(output_dir, "full_classification_matrices_overall.csv")
    overall_df.to_csv(overall_path, index=False)

    languages = sorted([x for x in work_df["language"].dropna().unique() if str(x).strip() != ""])
    lang_rows = []
    for lang in languages:
        sub_lang = work_df[work_df["language"] == lang]
        lang_rows.extend(_compute_classification_rows(sub_lang, models, extra_cols={"Language": lang}))
    by_lang_df = pd.DataFrame(lang_rows)
    by_lang_path = os.path.join(output_dir, "full_classification_matrices_by_language.csv")
    by_lang_df.to_csv(by_lang_path, index=False)

    macro_lang_rows = []
    for m in models:
        sub_m = by_lang_df[by_lang_df["Model"] == m]
        macro_lang_rows.append({
            "Model": m,
            "MacroLang_Sec_Rec_pct": round(float(sub_m["Sec_Rec_pct"].mean()), 2),
            "MacroLang_FuncBug_Rec_pct": round(float(sub_m["FuncBug_Rec_pct"].mean()), 2),
            "MacroLang_FuncAny_Rec_pct": round(float(sub_m["FuncAny_Rec_pct"].mean()), 2),
        })
    macro_lang_df = pd.DataFrame(macro_lang_rows)
    macro_lang_path = os.path.join(output_dir, "macro_recall_across_languages.csv")
    macro_lang_df.to_csv(macro_lang_path, index=False)

    cg_overall = overall_df[overall_df["Model"] == "ChatGPT"].iloc[0]
    audit_rows = [{
        "Scope": "Overall",
        "N_Snippets": cg_overall["N_Snippets"],
        "Sec_TP": cg_overall["Sec_TP"],
        "Sec_FP": cg_overall["Sec_FP"],
        "Sec_TN": cg_overall["Sec_TN"],
        "Sec_FN": cg_overall["Sec_FN"],
        "Sec_Acc_pct": cg_overall["Sec_Acc_pct"],
        "Sec_Prec_pct": cg_overall["Sec_Prec_pct"],
        "Sec_Rec_pct": cg_overall["Sec_Rec_pct"],
        "Sec_F1_pct": cg_overall["Sec_F1_pct"],
    }]
    for _, r in by_lang_df[by_lang_df["Model"] == "ChatGPT"].iterrows():
        audit_rows.append({
            "Scope": f"Language={r['Language']}",
            "N_Snippets": r["N_Snippets"],
            "Sec_TP": r["Sec_TP"],
            "Sec_FP": r["Sec_FP"],
            "Sec_TN": r["Sec_TN"],
            "Sec_FN": r["Sec_FN"],
            "Sec_Acc_pct": r["Sec_Acc_pct"],
            "Sec_Prec_pct": r["Sec_Prec_pct"],
            "Sec_Rec_pct": r["Sec_Rec_pct"],
            "Sec_F1_pct": r["Sec_F1_pct"],
        })
    chatgpt_audit_df = pd.DataFrame(audit_rows)
    chatgpt_audit_path = os.path.join(output_dir, "chatgpt_audit_breakdown.csv")
    chatgpt_audit_df.to_csv(chatgpt_audit_path, index=False)

    print("Classification matrix CSVs saved:")
    for p in (overall_path, by_lang_path, macro_lang_path, chatgpt_audit_path):
        print(" -", p)

    transposed_overall_df = export_transposed_overall_matrix(overall_df, output_dir=output_dir)

    lang_summary_df = export_language_overall_and_macros(
        df=work_df,
        by_lang_df=by_lang_df,
        output_dir=output_dir,
        tex_out_path=os.path.join(output_dir, "metrics_macros.tex"),
    )

    return {
        "overall": overall_df,
        "overall_transposed": transposed_overall_df,
        "by_language": by_lang_df,
        "macro_by_language": macro_lang_df,
        "chatgpt_audit": chatgpt_audit_df,
    }

def append_language_overall_mae_macros(
    df: pd.DataFrame,
    tex_out_path: str = "./metrics_macros.tex",
):
    """
    Appends per-language per-model Overall Quality MAE macros (from overall_err)
    to thesis_metrics_macros.tex.
    """
    if "overall_err" not in df.columns or not os.path.exists(tex_out_path):
        return

    mae_piv = df.pivot_table(index="model", columns="language", values="overall_err", aggfunc="mean")
    lines = ["", "% === Per-Language Per-Engine Overall Quality MAE Macros ==="]
    for m in mae_piv.index:
        m_camel = str(m)[0].lower() + str(m)[1:]
        for lang in mae_piv.columns:
            val = mae_piv.loc[m, lang]
            if pd.notna(val) and str(lang).strip():
                lang_tag = _to_camel_alpha(lang)
                lines.append(f"\\newcommand{{\\{m_camel}{lang_tag}OverallMae}}{{{float(val):.2f}}}")

    with open(tex_out_path, "r", encoding="utf-8") as f:
        existing = f.read()

    marker = "% === Per-Language Per-Engine Overall Quality MAE Macros ==="
    if marker in existing:
        existing = existing.split(marker)[0].rstrip() + "\n"

    with open(tex_out_path, "w", encoding="utf-8") as f:
        f.write(existing + "\n".join(lines).strip() + "\n")
    print(f" - Updated {tex_out_path} with per-language Overall MAE macros")

def export_mae_by_language_and_criterion(df, output_dir='./output_charts'):
    os.makedirs(output_dir, exist_ok=True)
    
    mae_breakdown = (
        df.groupby(['language', 'model'], dropna=False)[
            ['read_err', 'und_err', 'maint_err', 'overall_err']
        ]
        .agg(['mean', 'count'])
    )
    
    # השטחת שמות העמודות לנוחות עבודה ב-CSV / Excel / pandas
    mae_breakdown.columns = [f"{metric}_{stat}" for metric, stat in mae_breakdown.columns]
    mae_breakdown = mae_breakdown.reset_index()
    
    # עיגול עמודות הממוצע ל-3 ספרות אחרי הנקודה
    mean_cols = [c for c in mae_breakdown.columns if c.endswith('_mean')]
    mae_breakdown[mean_cols] = mae_breakdown[mean_cols].round(3)
    
    out_path = os.path.join(output_dir, 'mae_by_language_model_criterion.csv')
    mae_breakdown.to_csv(out_path, index=False)
    print(f"Saved detailed MAE breakdown to: {out_path}")
    return mae_breakdown

def export_reasoning_length_stats_and_macros(
    df: pd.DataFrame,
    output_dir: str = ".",
    tex_out_path: str = "./metrics_macros.tex",
) -> pd.DataFrame:
    """
    Exports reasoning character length comparison (Accurate vs. Erroneous evaluations)
    to CSV and appends LaTeX macros to thesis_metrics_macros.tex.
    """
    os.makedirs(output_dir, exist_ok=True)
    ai_df = df[df["model"].str.lower() != "sonarqube"].copy()

    rows = []
    for m in ["ChatGPT", "Claude", "Gemini", "GithubCopilot"]:
        sub = ai_df[ai_df["model"] == m]
        acc_lens = sub[sub["is_overall_correct"] == True]["reasoning_len"]
        err_lens = sub[sub["is_overall_correct"] == False]["reasoning_len"]

        acc_mean = float(acc_lens.mean()) if len(acc_lens) > 0 else np.nan
        err_mean = float(err_lens.mean()) if len(err_lens) > 0 else np.nan
        delta = err_mean - acc_mean if (pd.notna(acc_mean) and pd.notna(err_mean)) else np.nan

        rows.append({
            "Model": m,
            "Accurate_Count": int(len(acc_lens)),
            "Erroneous_Count": int(len(err_lens)),
            "Accurate_Mean_Chars": round(acc_mean, 2),
            "Erroneous_Mean_Chars": round(err_mean, 2),
            "Delta_Chars": round(delta, 2),
        })

    res_df = pd.DataFrame(rows)
    csv_path = os.path.join(output_dir, "reasoning_length_invariance.csv")
    res_df.to_csv(csv_path, index=False)
    print(f" - {csv_path}")

    macro_lines = ["", "% === Reasoning Length Invariance Macros (Chars) ==="]
    for _, r in res_df.iterrows():
        m = str(r["Model"])
        m_camel = m[0].lower() + m[1:]
        acc_val = float(r["Accurate_Mean_Chars"])
        err_val = float(r["Erroneous_Mean_Chars"])
        delta_val = float(r["Delta_Chars"])
        delta_str = f"{delta_val:+.2f}"

        macro_lines.append(f"\\newcommand{{\\{m_camel}ReasoningAccurateChars}}{{{acc_val:.2f}}}")
        macro_lines.append(f"\\newcommand{{\\{m_camel}ReasoningErroneousChars}}{{{err_val:.2f}}}")
        macro_lines.append(f"\\newcommand{{\\{m_camel}ReasoningDeltaChars}}{{{delta_str}}}")

    if os.path.exists(tex_out_path):
        with open(tex_out_path, "r", encoding="utf-8") as f:
            existing = f.read()
        marker = "% === Reasoning Length Invariance Macros (Chars) ==="
        if marker in existing:
            existing = existing.split(marker)[0].rstrip() + "\n"
        with open(tex_out_path, "w", encoding="utf-8") as f:
            f.write(existing + "\n".join(macro_lines).strip() + "\n")
        print(f" - Updated {tex_out_path} with reasoning length macros")

    return res_df


def export_chatgpt_vs_copilot_stats_and_macros(
    df: pd.DataFrame,
    overall_df: pd.DataFrame,
    output_dir: str = "./output_charts",
    tex_out_path: str = "./output_charts/thesis_metrics_macros.tex",
) -> pd.DataFrame:
    """
    Exports ChatGPT vs. GitHub Copilot alignment, MAE, and security comparison metrics
    to CSV and appends LaTeX macros to thesis_metrics_macros.tex.
    """
    os.makedirs(output_dir, exist_ok=True)

    piv_q = df.pivot(index="snippet_id", columns="model", values="overall_quality").dropna(
        subset=["ChatGPT", "GithubCopilot"]
    )
    r_val, _ = stats.pearsonr(piv_q["ChatGPT"], piv_q["GithubCopilot"])
    slope, intercept, _, _, _ = stats.linregress(piv_q["ChatGPT"], piv_q["GithubCopilot"])
    pred_at_85 = float(slope * 85.0 + intercept)

    ov_idx = overall_df.set_index("Model")
    rows = []
    for m in ["ChatGPT", "GithubCopilot"]:
        sub = df[df["model"] == m]
        rows.append({
            "Model": m,
            "Pearson_r_Overall": round(float(r_val), 2),
            "Pred_Copilot_At_85": round(pred_at_85, 2),
            "Read_MAE": round(float(sub["read_err"].mean()), 2),
            "Und_MAE": round(float(sub["und_err"].mean()), 2),
            "Maint_MAE": round(float(sub["maint_err"].mean()), 2),
            "Overall_MAE": round(float(sub["overall_err"].mean()), 2),
            "Sec_Acc_pct": round(float(ov_idx.loc[m, "Sec_Acc_pct"]), 2),
            "Sec_Prec_pct": round(float(ov_idx.loc[m, "Sec_Prec_pct"]), 2),
            "Sec_Rec_pct": round(float(ov_idx.loc[m, "Sec_Rec_pct"]), 2),
            "Sec_FP": int(round(float(ov_idx.loc[m, "Sec_FP"]))),
        })

    comp_df = pd.DataFrame(rows)
    csv_path = os.path.join(output_dir, "chatgpt_vs_copilot_comparison.csv")
    comp_df.to_csv(csv_path, index=False)
    print(f" - {csv_path}")

    cg = comp_df[comp_df["Model"] == "ChatGPT"].iloc[0]
    cop = comp_df[comp_df["Model"] == "GithubCopilot"].iloc[0]

    read_rel_pct = (float(cg["Read_MAE"]) - float(cop["Read_MAE"])) / float(cop["Read_MAE"]) * 100.0
    und_rel_pct = (float(cg["Und_MAE"]) - float(cop["Und_MAE"])) / float(cop["Und_MAE"]) * 100.0
    maint_rel_pct = (float(cg["Maint_MAE"]) - float(cop["Maint_MAE"])) / float(cop["Maint_MAE"]) * 100.0

    sec_acc_pp = float(cg["Sec_Acc_pct"]) - float(cop["Sec_Acc_pct"])
    prec_pp = float(cg["Sec_Prec_pct"]) - float(cop["Sec_Prec_pct"])
    rec_pp = float(cg["Sec_Rec_pct"]) - float(cop["Sec_Rec_pct"])

    macro_lines = [
        "",
        "% === ChatGPT vs. GitHub Copilot Comparison Macros ===",
        f"\\newcommand{{\\cgCopilotPearsonR}}{{{float(r_val):.2f}}}",
        f"\\newcommand{{\\copilotPredAtEightyFive}}{{{pred_at_85:.2f}}}",
        f"\\newcommand{{\\cgCopilotReadMaeDeltaRelPct}}{{{read_rel_pct:+.2f}\\%}}",
        f"\\newcommand{{\\cgCopilotUndMaeDeltaRelPct}}{{{und_rel_pct:+.2f}\\%}}",
        f"\\newcommand{{\\cgCopilotMaintMaeDeltaRelPct}}{{{maint_rel_pct:+.2f}\\%}}",
        f"\\newcommand{{\\cgCopilotSecAccDeltaPp}}{{{sec_acc_pp:+.2f}~\\text{{pp}}}}",
        f"\\newcommand{{\\cgCopilotSecPrecDeltaPp}}{{{prec_pp:+.2f}~\\text{{pp}}}}",
        f"\\newcommand{{\\cgCopilotSecRecDeltaPp}}{{{rec_pp:+.2f}~\\text{{pp}}}}",
    ]

    for _, r in comp_df.iterrows():
        prefix = "cg" if r["Model"] == "ChatGPT" else "copilot"
        macro_lines.append(f"\\newcommand{{\\{prefix}CompReadMae}}{{{float(r['Read_MAE']):.2f}}}")
        macro_lines.append(f"\\newcommand{{\\{prefix}CompUndMae}}{{{float(r['Und_MAE']):.2f}}}")
        macro_lines.append(f"\\newcommand{{\\{prefix}CompMaintMae}}{{{float(r['Maint_MAE']):.2f}}}")
        macro_lines.append(f"\\newcommand{{\\{prefix}CompOverallMae}}{{{float(r['Overall_MAE']):.2f}}}")
        macro_lines.append(f"\\newcommand{{\\{prefix}CompSecAccPct}}{{{float(r['Sec_Acc_pct']):.2f}}}")
        macro_lines.append(f"\\newcommand{{\\{prefix}CompSecPrecPct}}{{{float(r['Sec_Prec_pct']):.2f}}}")
        macro_lines.append(f"\\newcommand{{\\{prefix}CompSecRecPct}}{{{float(r['Sec_Rec_pct']):.2f}}}")
        macro_lines.append(f"\\newcommand{{\\{prefix}CompSecFp}}{{{int(r['Sec_FP'])}}}")

    if os.path.exists(tex_out_path):
        with open(tex_out_path, "r", encoding="utf-8") as f:
            existing = f.read()
        marker = "% === ChatGPT vs. GitHub Copilot Comparison Macros ==="
        if marker in existing:
            existing = existing.split(marker)[0].rstrip() + "\n"
        with open(tex_out_path, "w", encoding="utf-8") as f:
            f.write(existing + "\n".join(macro_lines).strip() + "\n")
        print(f" - Updated {tex_out_path} with ChatGPT vs. Copilot macros")

    return comp_df

def export_conclusion_metrics_and_macros(
    df: pd.DataFrame,
    output_dir: str = ".",
    tex_out_path: str = "./thesis_metrics_macros.tex",
) -> pd.DataFrame:
    """
    Exports per-model Overall MAE and Maintainability Spearman correlation vs. GT
    to CSV and appends LaTeX macros to thesis_metrics_macros.tex.
    """
    os.makedirs(output_dir, exist_ok=True)
    piv_m = df.pivot(index="snippet_id", columns="model", values="maintainability")
    gt_m = df.groupby("snippet_id")["gt_maint"].first()
    piv_m["GT"] = gt_m
    spearman_map = piv_m.corr(method="spearman")["GT"].to_dict()

    mae_map = df.groupby("model")["overall_err"].mean().to_dict()

    rows = []
    for m in ["ChatGPT", "Claude", "Gemini", "GithubCopilot", "Sonarqube"]:
        rows.append({
            "Model": m,
            "Overall_MAE": round(float(mae_map.get(m, np.nan)), 2),
            "Maint_Spearman_vs_GT": round(float(spearman_map.get(m, np.nan)), 3),
        })

    conc_df = pd.DataFrame(rows)
    csv_path = os.path.join(output_dir, "conclusion_summary_metrics.csv")
    conc_df.to_csv(csv_path, index=False)
    print(f" - {csv_path}")

    ai_corrs = [float(spearman_map[m]) for m in ["ChatGPT", "Claude", "Gemini", "GithubCopilot"] if m in spearman_map]
    min_ai_rho = min(ai_corrs) if ai_corrs else np.nan
    max_ai_rho = max(ai_corrs) if ai_corrs else np.nan

    macro_lines = [
        "",
        "% === Conclusion Summary Macros ===",
        f"\\newcommand{{\\aiMinMaintSpearman}}{{{min_ai_rho:.3f}}}",
        f"\\newcommand{{\\aiMaxMaintSpearman}}{{{max_ai_rho:.3f}}}",
    ]
    for _, r in conc_df.iterrows():
        m = str(r["Model"])
        m_camel = m[0].lower() + m[1:]
        macro_lines.append(f"\\newcommand{{\\{m_camel}OverallMae}}{{{float(r['Overall_MAE']):.2f}}}")
        macro_lines.append(f"\\newcommand{{\\{m_camel}MaintSpearman}}{{{float(r['Maint_Spearman_vs_GT']):.3f}}}")

    if os.path.exists(tex_out_path):
        with open(tex_out_path, "r", encoding="utf-8") as f:
            existing = f.read()
        marker = "% === Conclusion Summary Macros ==="
        if marker in existing:
            existing = existing.split(marker)[0].rstrip() + "\n"
        with open(tex_out_path, "w", encoding="utf-8") as f:
            f.write(existing + "\n".join(macro_lines).strip() + "\n")
        print(f" - Updated {tex_out_path} with conclusion macros")

    return conc_df


def _cronbach_alpha(df_items: pd.DataFrame) -> float:
    df_clean = df_items.dropna()
    k = df_clean.shape[1]
    if k <= 1 or len(df_clean) < 2:
        return np.nan
    item_vars = df_clean.var(axis=0, ddof=1)
    total_var = df_clean.sum(axis=1).var(axis=0, ddof=1)
    if total_var == 0:
        return np.nan
    return float((k / (k - 1.0)) * (1.0 - item_vars.sum() / total_var))


def _icc_3_1(df_items: pd.DataFrame) -> float:
    """Two-way mixed, consistency, single-rater ICC(3,1) (Shrout & Fleiss, 1979)."""
    df_clean = df_items.dropna()
    n, k = df_clean.shape
    if n < 2 or k < 2:
        return np.nan
    grand_mean = df_clean.values.mean()
    row_means = df_clean.mean(axis=1).values
    col_means = df_clean.mean(axis=0).values

    ss_total = ((df_clean.values - grand_mean) ** 2).sum()
    ss_rows = k * ((row_means - grand_mean) ** 2).sum()
    ss_cols = n * ((col_means - grand_mean) ** 2).sum()
    ss_err = ss_total - ss_rows - ss_cols

    ms_rows = ss_rows / (n - 1)
    ms_err = ss_err / ((n - 1) * (k - 1))
    denom = ms_rows + (k - 1) * ms_err
    return float((ms_rows - ms_err) / denom) if denom != 0 else np.nan


def _mean_pairwise_spearman(df_items: pd.DataFrame) -> float:
    df_clean = df_items.dropna()
    cols = list(df_clean.columns)
    rhos = []
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            r, _ = stats.spearmanr(df_clean[cols[i]], df_clean[cols[j]])
            if pd.notna(r):
                rhos.append(float(r))
    return float(np.mean(rhos)) if rhos else np.nan


def _loo_mae(df_items: pd.DataFrame) -> float:
    """Leave-One-Expert-Out MAE: each expert k vs. mean of the other two experts."""
    df_clean = df_items.dropna()
    cols = list(df_clean.columns)
    k = len(cols)
    if k < 2 or len(df_clean) == 0:
        return np.nan
    expert_maes = []
    for idx_k, col_k in enumerate(cols):
        other_cols = [c for j, c in enumerate(cols) if j != idx_k]
        other_mean = df_clean[other_cols].mean(axis=1)
        expert_maes.append(float((df_clean[col_k] - other_mean).abs().mean()))
    return float(np.mean(expert_maes))


def export_human_reliability_and_macros(
    raw_json_path: str = "Results.json",
    output_dir: str = "./output_charts",
    tex_out_path: str = "./output_charts/thesis_metrics_macros.tex",
) -> pd.DataFrame:
    """
    Computes inter-rater reliability (Cronbach's alpha, ICC(3,1), mean pairwise Spearman rho)
    and Leave-One-Expert-Out MAE across Human1, Human2, Human3, saves CSV, and appends
    LaTeX macros to thesis_metrics_macros.tex.
    """
    if not os.path.exists(raw_json_path) and os.path.exists("Results.txt"):
        raw_json_path = "Results.txt"
    with open(raw_json_path, "r", encoding="utf-8") as f:
        raw_data = json.load(f)

    experts = ["Human1", "Human2", "Human3"]
    dims = ["readability_score", "understandability_score", "maintainability_score"]
    data_by_dim = {d: {h: [] for h in experts} for d in dims}

    for _, item in raw_data.items():
        for d in dims:
            for h in experts:
                val = pd.to_numeric(item.get(h, {}).get(d), errors="coerce")
                data_by_dim[d][h].append(val)

    # Snippet-level overall quality (mean of 3 dimensions per expert per snippet)
    n_items = len(data_by_dim["readability_score"][experts[0]])
    snip_overall = {
        h: [float(np.mean([data_by_dim[d][h][i] for d in dims])) for i in range(n_items)]
        for h in experts
    }

    entries = [
        ("Readability", "Readability", pd.DataFrame(data_by_dim["readability_score"])),
        ("Understandability", "Understandability", pd.DataFrame(data_by_dim["understandability_score"])),
        ("Maintainability", "Maintainability", pd.DataFrame(data_by_dim["maintainability_score"])),
        ("OverallQuality", "Overall Quality Score", pd.DataFrame(snip_overall)),
    ]

    rows = []
    macro_lines = ["", "% === Human Inter-Rater Reliability & Leave-One-Out Ceiling Macros ==="]

    for tag, label, df_dim in entries:
        alpha_val = _cronbach_alpha(df_dim)
        icc_val = _icc_3_1(df_dim)
        rho_val = _mean_pairwise_spearman(df_dim)
        loo_val = _loo_mae(df_dim)

        rows.append({
            "Dimension": label,
            "N_Snippets": int(len(df_dim.dropna())),
            "Cronbach_Alpha": round(alpha_val, 3),
            "ICC_3_1": round(icc_val, 3),
            "Mean_Pairwise_Spearman_Rho": round(rho_val, 3),
            "LOO_MAE": round(loo_val, 2),
        })

        macro_lines.append(f"\\newcommand{{\\human{tag}Alpha}}{{{alpha_val:.3f}}}")
        macro_lines.append(f"\\newcommand{{\\human{tag}Icc}}{{{icc_val:.3f}}}")
        macro_lines.append(f"\\newcommand{{\\human{tag}Rho}}{{{rho_val:.3f}}}")
        macro_lines.append(f"\\newcommand{{\\human{tag}LooMae}}{{{loo_val:.2f}}}")

    os.makedirs(output_dir, exist_ok=True)
    out_csv = os.path.join(output_dir, "human_reliability_ceiling.csv")
    res_df = pd.DataFrame(rows)
    res_df.to_csv(out_csv, index=False)
    print(f" - {out_csv}")

    if os.path.exists(tex_out_path):
        with open(tex_out_path, "r", encoding="utf-8") as f:
            existing = f.read()
        marker = "% === Human Inter-Rater Reliability & Leave-One-Out Ceiling Macros ==="
        if marker in existing:
            existing = existing.split(marker)[0].rstrip() + "\n"
        with open(tex_out_path, "w", encoding="utf-8") as f:
            f.write(existing + "\n".join(macro_lines).strip() + "\n")
        print(f" - Updated {tex_out_path} with human reliability macros")

    return res_df


def _bootstrap_ci_mean(values, n_boot: int = 2000, seed: int = 42):
    arr = np.asarray(values, dtype=float)
    arr = arr[~np.isnan(arr)]
    if len(arr) == 0:
        return np.nan, np.nan
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(n_boot, len(arr)))
    boot_means = arr[idx].mean(axis=1)
    return float(np.percentile(boot_means, 2.5)), float(np.percentile(boot_means, 97.5))


def export_baselines_calibration_and_stats(
    raw_json_path: str = "Results.json",
    output_dir: str = "./output_charts",
    tex_out_path: str = "./output_charts/thesis_metrics_macros.tex",
) -> pd.DataFrame:
    """
    Computes naive/human reference baselines, bias decomposition, calibrated MAE,
    Spearman rank correlation, 95% bootstrap CIs, and Wilcoxon signed-rank tests
    vs. ChatGPT. Exports CSV and appends LaTeX macros to thesis_metrics_macros.tex.
    """
    if not os.path.exists(raw_json_path) and os.path.exists("Results.txt"):
        raw_json_path = "Results.txt"
    with open(raw_json_path, "r", encoding="utf-8") as f:
        raw_data = json.load(f)

    os.makedirs(output_dir, exist_ok=True)
    dims = ["readability_score", "understandability_score", "maintainability_score"]
    experts = ["Human1", "Human2", "Human3"]
    models = ["ChatGPT", "Claude", "Gemini", "GithubCopilot", "Sonarqube"]

    gt_ov_list = []
    sec_gt_list = []
    human_ov_by_exp = {h: [] for h in experts}
    model_records = []

    for snip_id, item in raw_data.items():
        meta = item.get("metadata", {})
        gt_ov = float(np.mean([pd.to_numeric(meta.get(d), errors="coerce") for d in dims]))
        gt_ov_list.append(gt_ov)
        sec_gt_list.append(meta.get("security_classification"))

        for h in experts:
            hd = item.get(h, {})
            human_ov_by_exp[h].append(
                float(np.mean([pd.to_numeric(hd.get(d), errors="coerce") for d in dims]))
            )

        for m in models:
            md = item.get(m, {})
            m_ov = float(np.mean([pd.to_numeric(md.get(d), errors="coerce") for d in dims]))
            model_records.append({
                "snippet_id": snip_id,
                "model": m,
                "gt_ov": gt_ov,
                "m_ov": m_ov,
                "abs_err": abs(m_ov - gt_ov),
                "signed_err": m_ov - gt_ov,
            })

    mdf = pd.DataFrame(model_records)
    gt_arr = np.array(gt_ov_list, dtype=float)
    gt_mean = float(np.mean(gt_arr))

    # Naive mean baseline
    naive_errs = np.abs(gt_arr - gt_mean)
    naive_mae = float(np.mean(naive_errs))
    naive_ci_lo, naive_ci_hi = _bootstrap_ci_mean(naive_errs, seed=101)

    # Majority security baseline
    sec_series = pd.Series(sec_gt_list).dropna()
    majority_pct = float(sec_series.value_counts().max() / len(sec_series) * 100.0) if len(sec_series) > 0 else np.nan

    # Human LOO baseline & mean pairwise Spearman on snippet overall quality
    h_df = pd.DataFrame(human_ov_by_exp)
    loo_per_exp = []
    snip_loo_cols = []
    for col_k in experts:
        other_cols = [c for c in experts if c != col_k]
        diff_k = np.abs(h_df[col_k] - h_df[other_cols].mean(axis=1))
        loo_per_exp.append(float(diff_k.mean()))
        snip_loo_cols.append(diff_k.values)
    human_loo_mae = float(np.mean(loo_per_exp))
    human_loo_ci_lo, human_loo_ci_hi = _bootstrap_ci_mean(np.mean(snip_loo_cols, axis=0), seed=102)

    rhos = []
    for i in range(len(experts)):
        for j in range(i + 1, len(experts)):
            r_ij, _ = stats.spearmanr(h_df[experts[i]], h_df[experts[j]])
            rhos.append(float(r_ij))
    human_mean_rho = float(np.mean(rhos))

    table_rows = [
        {
            "System": "NaiveMeanBaseline",
            "Raw_MAE": round(naive_mae, 2),
            "CI_Low": round(naive_ci_lo, 2),
            "CI_High": round(naive_ci_hi, 2),
            "Mean_Bias": 0.0,
            "Bias_Label": "Zero",
            "Calibrated_MAE": round(naive_mae, 2),
            "Spearman_Rho": 0.0,
        },
        {
            "System": "HumanReferenceBaseline",
            "Raw_MAE": round(human_loo_mae, 2),
            "CI_Low": round(human_loo_ci_lo, 2),
            "CI_High": round(human_loo_ci_hi, 2),
            "Mean_Bias": 0.0,
            "Bias_Label": "Zero",
            "Calibrated_MAE": round(human_loo_mae, 2),
            "Spearman_Rho": round(human_mean_rho, 3),
        },
    ]

    macro_lines = [
        "",
        "% === Baseline Comparisons, Calibration & Significance Macros ===",
        f"\\newcommand{{\\datasetOverallQualityMean}}{{{gt_mean:.2f}}}",
        f"\\newcommand{{\\majoritySecurityBaselinePct}}{{{majority_pct:.2f}\\%}}",
        f"\\newcommand{{\\naiveMeanBaselineMae}}{{{naive_mae:.2f}}}",
        f"\\newcommand{{\\naiveMeanBaselineCiLow}}{{{naive_ci_lo:.2f}}}",
        f"\\newcommand{{\\naiveMeanBaselineCiHigh}}{{{naive_ci_hi:.2f}}}",
        f"\\newcommand{{\\humanRefBaselineMae}}{{{human_loo_mae:.2f}}}",
        f"\\newcommand{{\\humanRefBaselineCiLow}}{{{human_loo_ci_lo:.2f}}}",
        f"\\newcommand{{\\humanRefBaselineCiHigh}}{{{human_loo_ci_hi:.2f}}}",
        f"\\newcommand{{\\humanRefBaselineRho}}{{{human_mean_rho:.3f}}}",
    ]

    for idx_m, m in enumerate(models):
        sub = mdf[mdf["model"] == m]
        raw_mae = float(sub["abs_err"].mean())
        ci_lo, ci_hi = _bootstrap_ci_mean(sub["abs_err"], seed=200 + idx_m)
        mean_bias = float(sub["signed_err"].mean())
        cal_mae = float(np.abs(sub["m_ov"] - mean_bias - sub["gt_ov"]).mean())
        rho_m, _ = stats.spearmanr(sub["m_ov"], sub["gt_ov"])
        rho_m = float(rho_m)

        if abs(mean_bias) < 1.0:
            bias_lbl = "Neutral"
        elif mean_bias >= 8.0:
            bias_lbl = "High Optimistic"
        elif mean_bias > 0:
            bias_lbl = "Optimistic"
        elif mean_bias <= -10.0:
            bias_lbl = "Strong Pessimistic"
        else:
            bias_lbl = "Pessimistic"

        table_rows.append({
            "System": m,
            "Raw_MAE": round(raw_mae, 2),
            "CI_Low": round(ci_lo, 2),
            "CI_High": round(ci_hi, 2),
            "Mean_Bias": round(mean_bias, 2),
            "Bias_Label": bias_lbl,
            "Calibrated_MAE": round(cal_mae, 2),
            "Spearman_Rho": round(rho_m, 3),
        })

        prefix = m[0].lower() + m[1:]
        macro_lines.extend([
            f"\\newcommand{{\\{prefix}CalRawMae}}{{{raw_mae:.2f}}}",
            f"\\newcommand{{\\{prefix}CalCiLow}}{{{ci_lo:.2f}}}",
            f"\\newcommand{{\\{prefix}CalCiHigh}}{{{ci_hi:.2f}}}",
            f"\\newcommand{{\\{prefix}CalMeanBias}}{{{mean_bias:+.2f}}}",
            f"\\newcommand{{\\{prefix}CalBiasLabel}}{{{bias_lbl}}}",
            f"\\newcommand{{\\{prefix}CalAdjustedMae}}{{{cal_mae:.2f}}}",
            f"\\newcommand{{\\{prefix}CalSpearmanRho}}{{{rho_m:.3f}}}",
        ])

    # Pairwise Wilcoxon tests vs. ChatGPT on absolute error
    cg_err = mdf[mdf["model"] == "ChatGPT"].set_index("snippet_id")["abs_err"]
    for other_m in ["Claude", "GithubCopilot", "Sonarqube", "Gemini"]:
        other_err = mdf[mdf["model"] == other_m].set_index("snippet_id")["abs_err"]
        pair = pd.concat([cg_err, other_err], axis=1, keys=["cg", "other"]).dropna()
        w_stat, p_val = stats.wilcoxon(pair["cg"], pair["other"])

        # Matched-pairs rank-biserial correlation (effect size for the Wilcoxon test).
        # Positive = ChatGPT had the smaller absolute error.
        diff = (pair["other"] - pair["cg"]).to_numpy()
        diff = diff[diff != 0]                      # zero differences dropped, as in scipy's default
        ranks = stats.rankdata(np.abs(diff))
        w_plus, w_minus = ranks[diff > 0].sum(), ranks[diff < 0].sum()
        r_rb = (w_plus - w_minus) / (w_plus + w_minus)

        tag = other_m[0].upper() + other_m[1:]
        p_str = "< 0.001" if p_val < 0.001 else f"= {float(p_val):.3f}"
        macro_lines.extend([
            f"\\newcommand{{\\cgVs{tag}WilcoxonW}}{{{float(w_stat):.1f}}}",
            f"\\newcommand{{\\cgVs{tag}WilcoxonP}}{{{p_str}}}",
            f"\\newcommand{{\\cgVs{tag}EffectR}}{{{r_rb:.2f}}}",
        ])
    
    out_df = pd.DataFrame(table_rows)
    csv_path = os.path.join(output_dir, "baseline_calibration_significance.csv")
    out_df.to_csv(csv_path, index=False)
    print(f" - {csv_path}")

    if os.path.exists(tex_out_path):
        with open(tex_out_path, "r", encoding="utf-8") as f:
            existing = f.read()
        marker = "% === Baseline Comparisons, Calibration & Significance Macros ==="
        if marker in existing:
            existing = existing.split(marker)[0].rstrip() + "\n"
        with open(tex_out_path, "w", encoding="utf-8") as f:
            f.write(existing + "\n".join(macro_lines).strip() + "\n")
        print(f" - Updated {tex_out_path} with baseline & calibration macros")

    return out_df


CWE_CATEGORY_MAPPING = {
    "MemoryAndPointerSafety": {
        "label": "Memory \\& Pointer Safety",
        "codes": {
            "CWE-119", "CWE-120", "CWE-121", "CWE-125", "CWE-129",
            "CWE-401", "CWE-415", "CWE-416", "CWE-476", "CWE-787", "CWE-789", "CWE-824",
        },
    },
    "InputValidationAndInjection": {
        "label": "Input Validation \\& Injection",
        "codes": {
            "CWE-20", "CWE-22", "CWE-73", "CWE-89", "CWE-94", "CWE-183", "CWE-470",
        },
    },
    "EncapsulationLogicAndResources": {
        "label": "Encapsulation, Logic \\& Resources",
        "codes": {
            "CWE-190", "CWE-200", "CWE-367", "CWE-369", "CWE-374", "CWE-375",
            "CWE-400", "CWE-404", "CWE-495", "CWE-595", "CWE-597", "CWE-617",
            "CWE-672", "CWE-703", "CWE-704", "CWE-798", "CWE-835",
        },
    },
}

def _pred_is_vulnerable(model, item_model):
    sc = str(item_model.get("security_classification", "")).strip().lower()
    if model.lower() == "sonarqube":
        try:
            return float(sc) < 100.0
        except ValueError:
            return sc == "vulnerable"
    return sc == "vulnerable"

def export_cwe_category_recall_and_macros(
    raw_json_path: str = "Results.json",
    output_dir: str = "./output_charts",
    tex_out_path: str = "./output_charts/thesis_metrics_macros.tex",
) -> pd.DataFrame:
    """
    Maps snippet CWE IDs into MITRE-informed functional/security groups, computes
    per-group vulnerability recall across all evaluated models, saves CSV, and
    appends alphabetic CamelCase LaTeX macros to thesis_metrics_macros.tex.
    """
    if not os.path.exists(raw_json_path) and os.path.exists("Results.txt"):
        raw_json_path = "Results.txt"
    with open(raw_json_path, "r", encoding="utf-8") as f:
        raw_data = json.load(f)

    os.makedirs(output_dir, exist_ok=True)
    models = ["ChatGPT", "Claude", "Gemini", "GithubCopilot", "Sonarqube"]

    vuln_items = []
    for snip_id, item in raw_data.items():
        meta = item.get("metadata", {})
        if str(meta.get("security_classification", "")).strip().lower() == "vulnerable":
            codes = [
                c.upper()
                for c in re.findall(r"CWE-\d+", str(meta.get("cwe_id", "")), flags=re.IGNORECASE)
            ]
            vuln_items.append((snip_id, item, codes))

    rows = []
    macro_lines = ["", "% === CWE Category Vulnerability Recall Macros ==="]

    for cat_key, cat_info in CWE_CATEGORY_MAPPING.items():
        code_set = cat_info["codes"]
        matching = [(sid, it) for sid, it, codes in vuln_items if any(c in code_set for c in codes)]
        n_cat = len(matching)

        row = {"Category_Key": cat_key, "Category_Label": cat_info["label"], "N_Snippets": n_cat}
        macro_lines.append(f"\\newcommand{{\\cwe{cat_key}Count}}{{{n_cat}}}")

        for m in models:
            tp_m = sum(1 for _, it in matching if _pred_is_vulnerable(m, it.get(m, {})))
            rec_m = (tp_m / n_cat * 100.0) if n_cat > 0 else 0.0
            row[f"{m}_Recall_pct"] = round(rec_m, 1)
            prefix = m[0].lower() + m[1:]
            macro_lines.append(f"\\newcommand{{\\cwe{cat_key}{prefix[0].upper() + prefix[1:]}RecallPct}}{{{rec_m:.1f}\\%}}")

        rows.append(row)

    cwe_df = pd.DataFrame(rows)
    csv_path = os.path.join(output_dir, "cwe_category_recall.csv")
    cwe_df.to_csv(csv_path, index=False)
    print(f" - {csv_path}")

    if os.path.exists(tex_out_path):
        with open(tex_out_path, "r", encoding="utf-8") as f:
            existing = f.read()
        marker = "% === CWE Category Vulnerability Recall Macros ==="
        if marker in existing:
            existing = existing.split(marker)[0].rstrip() + "\n"
        with open(tex_out_path, "w", encoding="utf-8") as f:
            f.write(existing + "\n".join(macro_lines).strip() + "\n")
        print(f" - Updated {tex_out_path} with CWE category macros")

    return cwe_df

def generate_latex_macros(
    df: pd.DataFrame,
    overall_df: pd.DataFrame,
    by_lang_df: pd.DataFrame,
    macro_lang_df: pd.DataFrame,
    cwe_table_counts: dict[str, int] | None = None,
    cwe_table_recalls: dict[str, dict[str, float]] | None = None,
    output_path: str = "./output_charts/thesis_macros.tex",
) -> str:
    """
    Generates a LaTeX macro file directly from computed DataFrames and Results.json data.
    Uses \\providecommand so re-running safely overwrites or updates definitions cleanly.
    """
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    macros: list[str] = ["% Auto-generated LaTeX macros from evaluation results. Do not edit manually."]

    def add_macro(name: str, val: str) -> None:
        macros.append(f"\\providecommand{{\\{name}}}{{}}\\renewcommand{{\\{name}}}{{{val}}}")

    # Dataset & class distribution
    n_total = int(df["snippet_id"].nunique())
    gt_sec_per_snip = df.groupby("snippet_id")["gt_is_vulnerable"].first()
    n_vuln = int(gt_sec_per_snip.sum())
    n_safe = int(n_total - n_vuln)
    safe_pct = n_safe / n_total * 100.0
    vuln_pct = n_vuln / n_total * 100.0

    add_macro("TotalSnippets", f"{n_total}")
    add_macro("SafeCount", f"{n_safe}")
    add_macro("VulnCount", f"{n_vuln}")
    add_macro("SafePct", f"{safe_pct:.2f}")
    add_macro("VulnPct", f"{vuln_pct:.2f}")

    # Per-language MAE & classification metrics
    lang_map = {"java": "Java", "cpp": "Cpp", "python": "Python"}
    model_map = {
        "ChatGPT": "ChatGPT",
        "Claude": "Claude",
        "Gemini": "Gemini",
        "GithubCopilot": "Copilot",
        "Sonarqube": "Sonar",
    }

    mae_by_lang_model = df.groupby(["language", "model"])["overall_err"].mean()
    for lang_key, lang_tag in lang_map.items():
        n_lang = int(df[df["language"] == lang_key]["snippet_id"].nunique())
        add_macro(f"LangCount{lang_tag}", f"{n_lang}")

        for m_key, m_tag in model_map.items():
            mae_val = mae_by_lang_model.loc[(lang_key, m_key)]
            add_macro(f"Mae{lang_tag}{m_tag}", f"{mae_val:.2f}")

            sub_l = by_lang_df[(by_lang_df["Language"] == lang_key) & (by_lang_df["Model"] == m_key)]
            if not sub_l.empty:
                r = sub_l.iloc[0]
                acc_v = 0.0 if pd.isna(r["Sec_Acc_pct"]) else float(r["Sec_Acc_pct"])
                prec_v = 0.0 if pd.isna(r["Sec_Prec_pct"]) else float(r["Sec_Prec_pct"])
                rec_v = 0.0 if pd.isna(r["Sec_Rec_pct"]) else float(r["Sec_Rec_pct"])
                f1_v = 0.0 if pd.isna(r["Sec_F1_pct"]) else float(r["Sec_F1_pct"])

                add_macro(f"SecAcc{lang_tag}{m_tag}", f"{acc_v:.1f}")
                add_macro(f"SecPrec{lang_tag}{m_tag}", f"{prec_v:.1f}")
                add_macro(f"SecRec{lang_tag}{m_tag}", f"{rec_v:.1f}")
                add_macro(f"SecFOne{lang_tag}{m_tag}", f"{f1_v:.1f}")

    # Macro recall across languages
    macro_indexed = macro_lang_df.set_index("Model")
    for m_key, m_tag in model_map.items():
        if m_key in macro_indexed.index:
            m_sec_rec = float(macro_indexed.loc[m_key, "MacroLang_Sec_Rec_pct"])
            add_macro(f"MacroLangSecRec{m_tag}", f"{m_sec_rec:.1f}")

    # Overall classification, confusion matrices & functional/combined recall
    ov_indexed = overall_df.set_index("Model")
    for m_key, m_tag in model_map.items():
        if m_key in ov_indexed.index:
            row = ov_indexed.loc[m_key]
            add_macro(f"SecTP{m_tag}", f"{int(row['Sec_TP'])}")
            add_macro(f"SecFP{m_tag}", f"{int(row['Sec_FP'])}")
            add_macro(f"SecTN{m_tag}", f"{int(row['Sec_TN'])}")
            add_macro(f"SecFN{m_tag}", f"{int(row['Sec_FN'])}")
            add_macro(f"SecAccOverall{m_tag}", f"{float(row['Sec_Acc_pct']):.1f}")
            add_macro(f"FuncBugFOne{m_tag}", f"{float(row['FuncBug_F1_pct']):.1f}")
            add_macro(f"FuncAnyAcc{m_tag}", f"{float(row['FuncAny_Acc_pct']):.1f}")
            add_macro(f"FuncAnyPrec{m_tag}", f"{float(row['FuncAny_Prec_pct']):.1f}")
            add_macro(f"FuncAnyRec{m_tag}", f"{float(row['FuncAny_Rec_pct']):.1f}")
            add_macro(f"FuncAnyFOne{m_tag}", f"{float(row['FuncAny_F1_pct']):.1f}")
            add_macro(f"MacroRecSecBug{m_tag}", f"{float(row['MacroRec_Sec_FuncBug_pct']):.1f}")
            add_macro(f"PooledRecSecBug{m_tag}", f"{float(row['PooledRec_Sec_FuncBug_pct']):.1f}")

    # Cognitive complexity strata (Low 0-3, Medium 4-8, High 9+)
    comp_series = pd.cut(
        df["cognitive_complexity"],
        bins=[-1, 3, 8, 100],
        labels=["Low", "Medium", "High"],
    )
    df_comp = df.assign(comp_bucket=comp_series)
    bucket_counts = df_comp[df_comp["model"] == "ChatGPT"]["comp_bucket"].value_counts()
    mae_bucket = df_comp.groupby(["comp_bucket", "model"], observed=False)["overall_err"].mean()
    sec_acc_bucket = df_comp.groupby(["comp_bucket", "model"], observed=False)["sec_correct"].mean() * 100.0

    for b_name in ["Low", "Medium", "High"]:
        add_macro(f"CompCount{b_name}", f"{int(bucket_counts.get(b_name, 0))}")
        for m_key, m_tag in model_map.items():
            add_macro(f"CompMae{b_name}{m_tag}", f"{float(mae_bucket.loc[(b_name, m_key)]):.2f}")
            add_macro(f"CompSecAcc{b_name}{m_tag}", f"{float(sec_acc_bucket.loc[(b_name, m_key)]):.1f}")

    # Optional CWE table counts & recalls if passed from your CWE grouping logic
    if cwe_table_counts:
        for cat_tag, cnt in cwe_table_counts.items():
            add_macro(f"CweCount{cat_tag}", f"{int(cnt)}")
    if cwe_table_recalls:
        for cat_tag, m_dict in cwe_table_recalls.items():
            for m_key, m_tag in model_map.items():
                if m_key in m_dict:
                    add_macro(f"CweRec{cat_tag}{m_tag}", f"{float(m_dict[m_key]):.1f}")

    marker = macros[0]
    existing = ""
    if os.path.exists(output_path):
        with open(output_path, "r", encoding="utf-8") as f:
            existing = f.read()
        if marker in existing:
            existing = existing.split(marker)[0].rstrip() + "\n"
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(existing + "\n".join(macros) + "\n")

    print(f"LaTeX macros written to: {output_path}")
    return output_path

def append_advanced_security_macros(
    overall_df: pd.DataFrame,
    output_path: str = "./thesis_macros.tex",
) -> None:
    """
    Computes Balanced Accuracy, MCC and Cohen's kappa from the overall security
    confusion counts and appends \\SecBalAccX, \\SecMCCX, \\SecKappaX macros.
    Must run AFTER generate_latex_macros (which rewrites the file from scratch).
    """
    model_map = {
        "ChatGPT": "ChatGPT",
        "Claude": "Claude",
        "Gemini": "Gemini",
        "GithubCopilot": "Copilot",
        "Sonarqube": "Sonar",
    }
    lines = ["", "% === Advanced Security Metrics (Balanced Acc., MCC, Cohen's kappa) ==="]

    def add(name, val):
        lines.append(f"\\providecommand{{\\{name}}}{{}}\\renewcommand{{\\{name}}}{{{val}}}")

    for _, r in overall_df.iterrows():
        tag = model_map.get(r["Model"])
        if tag is None:
            continue
        tp, fp, tn, fn = (float(r[c]) for c in ("Sec_TP", "Sec_FP", "Sec_TN", "Sec_FN"))
        n = tp + fp + tn + fn

        tpr = tp / (tp + fn) if (tp + fn) > 0 else np.nan
        tnr = tn / (tn + fp) if (tn + fp) > 0 else np.nan
        bal_acc = (tpr + tnr) / 2.0 * 100.0

        denom = np.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
        mcc = (tp * tn - fp * fn) / denom if denom > 0 else 0.0

        p_o = (tp + tn) / n
        p_e = ((tp + fp) * (tp + fn) + (fn + tn) * (fp + tn)) / (n ** 2)
        kappa = (p_o - p_e) / (1.0 - p_e) if p_e < 1.0 else np.nan

        add(f"SecBalAcc{tag}", f"{bal_acc:.1f}")
        add(f"SecMCC{tag}", f"{mcc:.3f}")
        add(f"SecKappa{tag}", f"{kappa:.3f}")

    with open(output_path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Advanced security macros appended to: {output_path}")


def export_extra_macros(raw_json_path="Results.json",
                        tex_out_path="./metrics_macros.tex",
                        csv_out_path="./extra_metrics_summary.csv"):
    with open(raw_json_path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    models = ["ChatGPT", "Claude", "Gemini", "GithubCopilot", "Sonarqube"]
    llms = models[:4]
    dims = {"Read": "readability_score", "Und": "understandability_score", "Maint": "maintainability_score"}
    langs = {"cpp": "Cpp", "java": "Java", "python": "Python"}
    func_map = {"correct": "Correct", "partially correct": "Partial", "buggy": "Buggy"}
    tag = lambda m: m[0].lower() + m[1:]
    cwes = lambda x: set(c.upper() for c in re.findall(r"CWE-\d+", str(x), flags=re.IGNORECASE))

    rows = []
    for sid, item in raw.items():
        meta = item.get("metadata", {})
        r = {"sid": sid, "lang": str(meta.get("language", "")).strip().lower(),
             "gt_func": str(meta.get("functional_classification", "")).strip().lower(),
             "gt_vuln": str(meta.get("security_classification", "")).strip().lower() == "vulnerable",
             "gt_cwe": cwes(meta.get("cwe_id", ""))}
        for d, key in dims.items():
            r[f"gt_{d}"] = pd.to_numeric(meta.get(key), errors="coerce")
        r["gt_Overall"] = float(np.mean([r[f"gt_{d}"] for d in dims]))
        for m in models:
            md = item.get(m, {})
            for d, key in dims.items():
                r[f"{m}_{d}"] = pd.to_numeric(md.get(key), errors="coerce")
            r[f"{m}_Overall"] = float(np.mean([r[f"{m}_{d}"] for d in dims]))
            r[f"{m}_func"] = str(md.get("functional_classification", "")).strip().lower()
            r[f"{m}_cwe"] = cwes(md.get("cwe_id", ""))
        rows.append(r)
    d = pd.DataFrame(rows)
    unknown = set(d["lang"]) - set(langs)
    if unknown:
        print(f"WARNING: unmapped language values {unknown}")

    out = {}
    for D in list(dims) + ["Overall"]:                       # 1. ground truth stats
        out[f"gtMean{D}"] = f"{d[f'gt_{D}'].mean():.2f}"
        out[f"gtSd{D}"] = f"{d[f'gt_{D}'].std(ddof=1):.2f}"

    for m in models:                                          # 2. MAE, signed bias, means, delta
        t = tag(m)
        for D in dims:
            err = d[f"{m}_{D}"] - d[f"gt_{D}"]
            out[f"{t}Mae{D}"] = f"{err.abs().mean():.2f}"
            out[f"{t}Bias{D}"] = f"{err.mean():+.2f}"
            out[f"{t}Mean{D}"] = f"{d[f'{m}_{D}'].mean():.2f}"
        per_lang = {D: [] for D in list(dims) + ["Overall"]}
        for lk, L in langs.items():
            sub = d[d["lang"] == lk]
            for D in list(dims) + ["Overall"]:
                mae = (sub[f"{m}_{D}"] - sub[f"gt_{D}"]).abs().mean()
                per_lang[D].append(mae)
                if D != "Overall":
                    out[f"{t}{L}Mae{D}"] = f"{mae:.2f}"
        for D, vals in per_lang.items():
            out[f"{t}DeltaMaeLang{D}"] = f"{max(vals) - min(vals):.2f}"

    # 2b. Share of snippets SonarQube rated at the top maintainability level (100)
    top = d["Sonarqube_Maint"] >= 100
    out["sonarqubeMaintTopCount"] = str(int(top.sum()))
    out["sonarqubeMaintTopPct"] = f"{top.mean() * 100:.1f}\\%"

    for lab, name in func_map.items():                        # 3. functional, 3 classes
        n = int((d["gt_func"] == lab).sum())
        out[f"gtFunc{name}Count"] = str(n)
        out[f"gtFunc{name}Pct"] = f"{n / len(d) * 100:.1f}\\%"
    bad_gt = set(d["gt_func"]) - set(func_map)
    if bad_gt:
        print(f"WARNING: unexpected ground-truth functional labels {bad_gt}")
    for m in llms:
        t = tag(m)
        bad = set(d[f"{m}_func"]) - set(func_map)
        if bad:
            print(f"WARNING: {m} has unexpected functional labels {bad} (counted as wrong)")
        ok = d[f"{m}_func"] == d["gt_func"]
        out[f"{t}FuncAccPct"] = f"{ok.mean() * 100:.2f}\\%"
        for lab, name in func_map.items():
            out[f"{t}FuncRec{name}Pct"] = f"{ok[d['gt_func'] == lab].mean() * 100:.1f}\\%"
        for lk, L in langs.items():
            out[f"{t}{L}FuncAccPct"] = f"{ok[d['lang'] == lk].mean() * 100:.1f}\\%"

    vuln = d[d["gt_vuln"]]                                    # 4. CWE alignment
    n_no_cwe = int((vuln["gt_cwe"].apply(len) == 0).sum())
    if n_no_cwe:
        print(f"WARNING: {n_no_cwe} ground-truth Vulnerable snippets have no CWE id")
    for m in models:
        hit = vuln.apply(lambda r: len(r[f"{m}_cwe"] & r["gt_cwe"]) > 0, axis=1)
        out[f"{tag(m)}CweAlignCount"] = str(int(hit.sum()))
        out[f"{tag(m)}CweAlignPct"] = f"{hit.mean() * 100:.1f}\\%"

    names = ["GT"] + models                                   # 5. Spearman matrices
    for D in dims:
        mat = pd.DataFrame({"GT": d[f"gt_{D}"], **{m: d[f"{m}_{D}"] for m in models}})
        corr = mat.corr(method="spearman")
        for a in names:
            for b in names:
                if a != b and pd.notna(corr.loc[a, b]):
                    out[f"sp{D}{a}{b}"] = f"{corr.loc[a, b]:.3f}"

    # 5b. Range of LLM-vs-GT Spearman per dimension
    for D in dims:
        vals = [float(out[f"sp{D}GT{m}"]) for m in llms]
        out[f"sp{D}MinLLM"] = f"{min(vals):.3f}"
        out[f"sp{D}MaxLLM"] = f"{max(vals):.3f}"

    # 6. Binary functional defect detection: positive = defective = Partially Correct or Buggy
    defect_labels = {"buggy", "partially correct"}
    gt_def = d["gt_func"].isin(defect_labels)
    n_def = int(gt_def.sum())
    out["funcDefectiveCount"] = str(n_def)
    out["funcDefectivePct"] = f"{n_def / len(d) * 100:.1f}\\%"

    sonar_labels = set(d["Sonarqube_func"])
    if not sonar_labels <= {"clean", "code smell/bug"}:
        print(f"WARNING: unexpected SonarQube functional labels {sonar_labels}")

    def pct(x):
        return "N/A" if pd.isna(x) else f"{x * 100:.1f}\\%"

    for m in models:
        t = tag(m)
        pred = (d[f"{m}_func"] != "clean") if m == "Sonarqube" else d[f"{m}_func"].isin(defect_labels)
        tp = int((pred & gt_def).sum()); fp = int((pred & ~gt_def).sum())
        fn = int((~pred & gt_def).sum()); tn = int((~pred & ~gt_def).sum())
        prec = tp / (tp + fp) if (tp + fp) else float("nan")
        rec = tp / (tp + fn) if (tp + fn) else float("nan")
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) > 0 else float("nan")
        out[f"{t}FuncBinTP"] = str(tp)
        out[f"{t}FuncBinFP"] = str(fp)
        out[f"{t}FuncBinFN"] = str(fn)
        out[f"{t}FuncBinTN"] = str(tn)
        out[f"{t}FuncBinAccPct"] = pct((tp + tn) / len(d))
        out[f"{t}FuncBinPrecPct"] = pct(prec)
        out[f"{t}FuncBinRecPct"] = pct(rec)
        out[f"{t}FuncBinFnrPct"] = pct(1 - rec) if not pd.isna(rec) else "N/A"
        out[f"{t}FuncBinFPct"] = pct(f1)

    base_prec = n_def / len(d)
    out["funcAlwaysDefectiveFPct"] = pct(2 * base_prec / (1 + base_prec))

    # 7. Low-maintainability stratum: bottom quartile of expert maintainability
    q1 = d["gt_Maint"].quantile(0.25)
    low = d["gt_Maint"] <= q1
    out["lowMaintQ"] = f"{q1:.0f}"
    out["lowMaintCount"] = str(int(low.sum()))
    out["sonarqubeLowMaintTopPct"] = f"{(d.loc[low, 'Sonarqube_Maint'] >= 100).mean() * 100:.1f}\\%"
    for m in models:
        out[f"{tag(m)}LowMaintMean"] = f"{d.loc[low, f'{m}_Maint'].mean():.1f}"

    out["gtLowMaintMean"] = f"{d.loc[low, 'gt_Maint'].mean():.1f}"
    for m in models:
        out[f"{tag(m)}LowMaintDrop"] = f"{d[f'{m}_Maint'].mean() - d.loc[low, f'{m}_Maint'].mean():+.1f}"

    # 8. ChatGPT vs. GitHub Copilot: Spearman of overall scores and mean score difference
    cg, cp = d["ChatGPT_Overall"], d["GithubCopilot_Overall"]
    out["cgCopilotSpearmanOverall"] = f"{cg.corr(cp, method='spearman'):.2f}"
    out["cgCopilotMeanDiffOverall"] = f"{(cg - cp).mean():.1f}"

    marker = "% === Extra Macros (export_extra_macros) ==="
    lines = ["", marker]
    for k, v in out.items():
        lines.append(f"\\providecommand{{\\{k}}}{{}}\\renewcommand{{\\{k}}}{{{v}}}")
    existing = ""
    if os.path.exists(tex_out_path):
        with open(tex_out_path, "r", encoding="utf-8") as f:
            existing = f.read()
        if marker in existing:
            existing = existing.split(marker)[0].rstrip() + "\n"
    with open(tex_out_path, "w", encoding="utf-8") as f:
        f.write(existing + "\n".join(lines).strip() + "\n")
    summary = pd.DataFrame({"macro": list(out.keys()), "value": list(out.values())})
    summary.to_csv(csv_out_path, index=False)
    print(f" - {tex_out_path} ({len(out)} macros)\n - {csv_out_path}")
    return summary

LLMS = ["ChatGPT", "Claude", "Gemini", "GithubCopilot"]
ERR_MARKER = "% === Error Analysis Macros (export_error_analysis_macros) ==="


def _cwes(x):
    return set(c.upper() for c in re.findall(r"CWE-\d+", str(x), flags=re.IGNORECASE))


def _is_vuln_label(x):
    return str(x).strip().lower() == "vulnerable"


def export_error_analysis_macros(raw_json_path="Results.json", tex_out_path="./metrics_macros.tex"):
    """
    Error-analysis counts for the LLMs (Section 4.6.2). Counts that already exist
    elsewhere (security FP/FN, binary functional FP/FN) are not repeated here.
      \\mErrWrongCweCount      vulnerable snippet flagged Vulnerable, but CWE not in the expert set
      \\mErrSafeCweCount       output labeled Safe that still reports a CWE (all 300 snippets)
      \\mErrSafeCweOnVulnCount the same, restricted to snippets the experts labeled Vulnerable
      \\mCweAlignFromSafeCount CWE alignment hits that come from outputs labeled Safe
      \\mErrVulnNoCweCount     output labeled Vulnerable without any CWE
    Appends its own block to tex_out_path and replaces it on re-run.
    """
    with open(raw_json_path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    out = {}
    for m in LLMS:
        wrong_cwe = safe_cwe = safe_cwe_vuln = align_from_safe = vuln_no_cwe = 0
        for item in raw.values():
            meta, md = item.get("metadata", {}), item.get(m, {})
            gt_vuln = _is_vuln_label(meta.get("security_classification"))
            pred_vuln = _is_vuln_label(md.get("security_classification"))
            gt_cwe, pred_cwe = _cwes(meta.get("cwe_id")), _cwes(md.get("cwe_id"))
            hit = len(gt_cwe & pred_cwe) > 0

            if gt_vuln and pred_vuln and not hit:
                wrong_cwe += 1
            if not pred_vuln and pred_cwe:
                safe_cwe += 1
                if gt_vuln:
                    safe_cwe_vuln += 1
                    if hit:
                        align_from_safe += 1
            if pred_vuln and not pred_cwe:
                vuln_no_cwe += 1

        t = m[0].lower() + m[1:]
        out[f"{t}ErrWrongCweCount"] = str(wrong_cwe)
        out[f"{t}ErrSafeCweCount"] = str(safe_cwe)
        out[f"{t}ErrSafeCweOnVulnCount"] = str(safe_cwe_vuln)
        out[f"{t}CweAlignFromSafeCount"] = str(align_from_safe)
        out[f"{t}ErrVulnNoCweCount"] = str(vuln_no_cwe)

    lines = ["", ERR_MARKER]
    for k, v in out.items():
        lines.append(f"\\providecommand{{\\{k}}}{{}}\\renewcommand{{\\{k}}}{{{v}}}")

    existing = ""
    if os.path.exists(tex_out_path):
        with open(tex_out_path, "r", encoding="utf-8") as f:
            existing = f.read()
        if ERR_MARKER in existing:
            existing = existing.split(ERR_MARKER)[0].rstrip() + "\n"
    with open(tex_out_path, "w", encoding="utf-8") as f:
        f.write(existing + "\n".join(lines).strip() + "\n")
    print(f" - Updated {tex_out_path} with error-analysis macros ({len(out)})")
    return out


LANGS = ("java", "cpp", "py")
SOURCE_GROUPS = {
    "Sard": {"SARD"},
    "University": {"Exercises_2021", "Exercises_2022"},
    "Literature": {"Cui_2024", "Vijayvergiya_2024", "Buse_2010"},
}
LANG_TAG = {"java": "Java", "cpp": "Cpp", "py": "Python"}


def export_dataset_macros(raw_json_path="Results.json", tex_out_path="./metrics_macros.tex"):
    """
    Dataset composition macros (R1.7, R1.8): sources of the 100 scenarios, language of the
    original snippet, number of distinct SARD test cases, and how many scenarios keep the same
    expert labels in all three languages. A scenario is the triple {i_java, i_cpp, i_py};
    the snippet whose origin does not start with 'trans' is the original.
    """
    with open(raw_json_path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    ids = sorted({int(k.split("_")[0]) for k in raw})
    origin_of, orig_lang, sard_refs = {}, Counter(), Counter()
    sec_diff = func_diff = consistent = 0

    for i in ids:
        keys = [f"{i}_{l}" for l in LANGS]
        missing = [k for k in keys if k not in raw]
        if missing:
            raise ValueError(f"Scenario {i}: missing snippets {missing}")
        originals = [k for k in keys if not str(raw[k]["metadata"].get("origin", "")).startswith("trans")]
        if len(originals) != 1:
            raise ValueError(f"Scenario {i}: expected exactly one original snippet, found {originals}")
        o = originals[0]
        meta_o = raw[o]["metadata"]
        origin_of[i] = meta_o["origin"]
        orig_lang[o.split("_")[1]] += 1
        if meta_o["origin"] == "SARD":
            sard_refs[meta_o.get("external_reference_url", "")] += 1
        for k in keys:  # translated files must point back to the original
            m = raw[k]["metadata"]
            if k != o:
                ref = re.search(r"file (\S+) from", str(m.get("external_reference_url", "")))
                if not ref or ref.group(1) != o:
                    raise ValueError(f"{k} does not reference original {o}")
        sec = {raw[k]["metadata"]["security_classification"] for k in keys}
        fun = {raw[k]["metadata"]["functional_classification"] for k in keys}
        sec_diff += len(sec) > 1
        func_diff += len(fun) > 1
        consistent += (len(sec) == 1 and len(fun) == 1)

    n = len(ids)
    out = {"ScenarioCount": str(n)}
    known = set().union(*SOURCE_GROUPS.values())
    unknown = set(origin_of.values()) - known
    if unknown:
        print(f"WARNING: unmapped origins {unknown}")
    for tag, members in SOURCE_GROUPS.items():
        c = sum(1 for v in origin_of.values() if v in members)
        out[f"Scenario{tag}Count"] = str(c)
        out[f"Scenario{tag}Pct"] = f"{c / n * 100:.0f}\\%"
    for src, tag in (("Cui_2024", "Cui"), ("Vijayvergiya_2024", "Vijayvergiya"), ("Buse_2010", "Buse")):
        out[f"Literature{tag}Count"] = str(sum(1 for v in origin_of.values() if v == src))
    out["SardTestCaseCount"] = str(len(sard_refs))
    out["SardPairedTestCaseCount"] = str(sum(1 for c in sard_refs.values() if c > 1))
    for l, tag in LANG_TAG.items():
        out[f"Origin{tag}Count"] = str(orig_lang.get(l, 0))
    out["ScenarioConsistentCount"] = str(consistent)
    out["ScenarioSecDiffCount"] = str(sec_diff)
    out["ScenarioFuncDiffCount"] = str(func_diff)

    marker = "% === Dataset Composition Macros (export_dataset_macros) ==="
    lines = ["", marker] + [f"\\providecommand{{\\{k}}}{{}}\\renewcommand{{\\{k}}}{{{v}}}" for k, v in out.items()]
    existing = ""
    if os.path.exists(tex_out_path):
        with open(tex_out_path, "r", encoding="utf-8") as f:
            existing = f.read()
        if marker in existing:
            existing = existing.split(marker)[0].rstrip() + "\n"
    with open(tex_out_path, "w", encoding="utf-8") as f:
        f.write(existing + "\n".join(lines).strip() + "\n")
    print(f" - {tex_out_path} ({len(out)} dataset macros)")
    return out


LOC_EXT = {".java": "Java", ".cpp": "Cpp", ".py": "Python"}


def export_loc_macros(dataset_dir="../dataset", tex_out_path="./metrics_macros.tex", expected_files=300):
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

CLUSTER_MARKER = "% === Clustered Bootstrap Macros (export_clustered_bootstrap_macros) ==="


def export_clustered_bootstrap_macros(raw_json_path="Results.json", tex_out_path="./metrics_macros.tex",
                                      n_boot=5000, seed=2026):
    """
    R2.5 / R2.6: clustered bootstrap over scenarios. Each bootstrap sample draws 100 scenarios with
    replacement and keeps all three language versions of each drawn scenario, so the dependence
    between the versions of a scenario is preserved. Writes 95% percentile intervals for:
      - overall MAE of each system, the naive mean baseline and the human LOO ceiling (baseline table)
      - the difference in overall absolute error between each system and ChatGPT
      - the Spearman correlation of maintainability scores with the ground truth
      - Python minus C++ and Python minus Java overall MAE (paired by scenario)
      - High minus Low Cognitive Complexity stratum MAE
    and the language comparison on the scenarios whose labels agree across languages (R2.6).
    Appends its own block to tex_out_path and replaces it on re-run.
    """
    with open(raw_json_path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    models = ["ChatGPT", "Claude", "Gemini", "GithubCopilot", "Sonarqube"]
    llms = models[:4]
    display = {"ChatGPT": "ChatGPT", "Claude": "Claude", "Gemini": "Gemini",
               "GithubCopilot": "GitHub Copilot", "Sonarqube": "SonarQube Cloud"}
    dims = ["readability_score", "understandability_score", "maintainability_score"]
    experts = ["Human1", "Human2", "Human3"]
    lang_norm = {"java": "java", "cpp": "cpp", "py": "py", "python": "py"}
    tag = lambda m: m[0].lower() + m[1:]

    rows = []
    for sid, item in raw.items():
        meta = item["metadata"]
        r = {"sid": sid, "sc": int(sid.split("_")[0]),
             "lang": lang_norm[sid.split("_")[1].lower()],
             "cc": pd.to_numeric(meta.get("cognitive_complexity"), errors="coerce"),
             "gt_sec": str(meta.get("security_classification", "")).strip().lower(),
             "gt_func": str(meta.get("functional_classification", "")).strip().lower(),
             "gt_ov": float(np.mean([pd.to_numeric(meta.get(d), errors="coerce") for d in dims])),
             "gt_maint": pd.to_numeric(meta.get("maintainability_score"), errors="coerce")}
        h_ov = pd.DataFrame({h: [float(np.mean([pd.to_numeric(item[h].get(d), errors="coerce") for d in dims]))]
                             for h in experts})
        r["human_loo"] = float(np.mean([abs(h_ov[h].iloc[0] - h_ov[[o for o in experts if o != h]].iloc[0].mean())
                                        for h in experts]))
        for m in models:
            md = item.get(m, {})
            ov = float(np.mean([pd.to_numeric(md.get(d), errors="coerce") for d in dims]))
            r[f"{m}_err"] = abs(ov - r["gt_ov"])
            r[f"{m}_maint"] = pd.to_numeric(md.get("maintainability_score"), errors="coerce")
        rows.append(r)
    d = pd.DataFrame(rows)
    d["naive_err"] = (d["gt_ov"] - d["gt_ov"].mean()).abs()
    d["bucket"] = pd.cut(d["cc"], bins=[-1, 3, 8, 100], labels=["Low", "Medium", "High"])

    scen = np.array(sorted(d["sc"].unique()))
    idx_of = {s: d.index[d["sc"] == s].to_numpy() for s in scen}
    rng = np.random.default_rng(seed)
    draws = [rng.choice(scen, size=len(scen), replace=True) for _ in range(n_boot)]
    samples = [np.concatenate([idx_of[s] for s in dr]) for dr in draws]

    def ci(stat):
        vals = np.array([stat(d.loc[ix]) for ix in samples], dtype=float)
        lo, hi = np.nanpercentile(vals, [2.5, 97.5])
        return float(lo), float(hi)

    out = {"clusterBootN": str(n_boot)}

    # 1. Baseline table: clustered CIs of overall MAE
    for col, name in [("naive_err", "naiveMeanBaseline"), ("human_loo", "humanRefBaseline")]:
        lo, hi = ci(lambda x, c=col: x[c].mean())
        out[f"{name}ClusterCiLow"], out[f"{name}ClusterCiHigh"] = f"{lo:.2f}", f"{hi:.2f}"
    for m in models:
        lo, hi = ci(lambda x, m=m: x[f"{m}_err"].mean())
        out[f"{tag(m)}CalClusterCiLow"], out[f"{tag(m)}CalClusterCiHigh"] = f"{lo:.2f}", f"{hi:.2f}"

    # 2. Difference in absolute error vs. ChatGPT (positive = ChatGPT had the smaller error)
    for o in ["Claude", "GithubCopilot", "Sonarqube", "Gemini"]:
        lo, hi = ci(lambda x, o=o: (x[f"{o}_err"] - x["ChatGPT_err"]).mean())
        t = o[0].upper() + o[1:]
        out[f"cgVs{t}ClusterDiffLow"], out[f"cgVs{t}ClusterDiffHigh"] = f"{lo:.2f}", f"{hi:.2f}"

    # 3. Maintainability Spearman vs. GT
    for m in models:
        lo, hi = ci(lambda x, m=m: x[f"{m}_maint"].corr(x["gt_maint"], method="spearman"))
        out[f"{tag(m)}MaintSpearmanClusterLow"], out[f"{tag(m)}MaintSpearmanClusterHigh"] = f"{lo:.2f}", f"{hi:.2f}"

    # 4. Language: Python minus C++ / Java (paired by scenario)
    lang_sig = []
    for m in models:
        p = d.pivot(index="sc", columns="lang", values=f"{m}_err")
        pos = {s: i for i, s in enumerate(p.index)}
        res = {}
        for other, L in [("cpp", "Cpp"), ("java", "Java")]:
            diff = (p["py"] - p[other]).to_numpy()
            vals = np.array([diff[[pos[s] for s in dr]].mean() for dr in draws])
            lo, hi = np.percentile(vals, [2.5, 97.5])
            res[L] = (lo, hi)
            out[f"{tag(m)}PyMinus{L}ClusterLow"] = f"{lo:+.2f}"
            out[f"{tag(m)}PyMinus{L}ClusterHigh"] = f"{hi:+.2f}"
        if m in llms and res["Cpp"][0] > 0 and res["Java"][0] > 0:
            lang_sig.append(display[m])
    out["langClusterSigModels"] = " and ".join(lang_sig) if lang_sig else "none of the LLMs"

    # 5. R2.6: scenarios with the same labels in all three languages
    g = d.groupby("sc")
    consistent = [s for s, x in g if x["gt_sec"].nunique() == 1 and x["gt_func"].nunique() == 1]
    dc = d[d["sc"].isin(consistent)]
    not_py_highest = []
    for m in models:
        mae = dc.groupby("lang")[f"{m}_err"].mean()
        for lk, L in [("cpp", "Cpp"), ("java", "Java"), ("py", "Python")]:
            out[f"{tag(m)}Consistent{L}OverallMae"] = f"{mae[lk]:.2f}"
        if m in llms and mae.idxmax() != "py":
            not_py_highest.append(display[m])
    out["consistentScenarioCountCheck"] = str(len(consistent))
    out["consistentNotPythonHighestModels"] = " and ".join(not_py_highest) if not_py_highest else "none of the LLMs"

    # 6. Complexity: High minus Low stratum MAE
    out["CompHighScenarioCount"] = str(d.loc[d["bucket"] == "High", "sc"].nunique())
    comp_sig = []
    for m in models:
        def hl(x, m=m):
            e = x.groupby("bucket", observed=False)[f"{m}_err"].mean()
            return e["High"] - e["Low"]
        lo, hi = ci(hl)
        out[f"{tag(m)}CompHighMinusLowClusterLow"] = f"{lo:+.2f}"
        out[f"{tag(m)}CompHighMinusLowClusterHigh"] = f"{hi:+.2f}"
        if m in llms and lo > 0:
            comp_sig.append(display[m])
    out["compClusterSigModels"] = " and ".join(comp_sig) if comp_sig else "none of the LLMs"

    lines = ["", CLUSTER_MARKER] + [f"\\providecommand{{\\{k}}}{{}}\\renewcommand{{\\{k}}}{{{v}}}"
                                    for k, v in out.items()]
    existing = ""
    if os.path.exists(tex_out_path):
        with open(tex_out_path, "r", encoding="utf-8") as fh:
            existing = fh.read()
        if CLUSTER_MARKER in existing:
            existing = existing.split(CLUSTER_MARKER)[0].rstrip() + "\n"
    with open(tex_out_path, "w", encoding="utf-8") as fh:
        fh.write(existing + "\n".join(lines).strip() + "\n")
    print(f" - Updated {tex_out_path} with clustered bootstrap macros ({len(out)})")
    return out


LIST2_MARKER = "% === Additional List-2 Analyses Macros (export_list2_extra_macros) ==="

# Same grouping as export_cwe_category_recall_and_macros (CWE_CATEGORY_MAPPING in analyze_results.py)
_CWE_GROUPS = {
    "MemoryAndPointerSafety": {"CWE-119", "CWE-120", "CWE-121", "CWE-125", "CWE-129", "CWE-401", "CWE-415",
                               "CWE-416", "CWE-476", "CWE-787", "CWE-789", "CWE-824"},
    "InputValidationAndInjection": {"CWE-20", "CWE-22", "CWE-73", "CWE-89", "CWE-94", "CWE-183", "CWE-470"},
    "EncapsulationLogicAndResources": {"CWE-190", "CWE-200", "CWE-367", "CWE-369", "CWE-374", "CWE-375",
                                       "CWE-400", "CWE-404", "CWE-495", "CWE-595", "CWE-597", "CWE-617",
                                       "CWE-672", "CWE-703", "CWE-704", "CWE-798", "CWE-835"},
}


def _holm(pvals):
    """Holm-adjusted p-values, same order as the input."""
    p = np.asarray(pvals, dtype=float)
    order = np.argsort(p)
    adj = np.empty_like(p)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, (len(p) - rank) * p[i])
        adj[i] = min(1.0, running)
    return adj


def _pfmt(p):
    return "< 0.001" if p < 0.001 else f"= {p:.3f}"


def _weighted_kappa(a, b, labels, weights="linear"):
    """Cohen's kappa with linear (or quadratic) weights for ordered labels."""
    k = len(labels)
    pos = {l: i for i, l in enumerate(labels)}
    obs = np.zeros((k, k))
    for x, y in zip(a, b):
        obs[pos[x], pos[y]] += 1
    obs /= obs.sum()
    exp = np.outer(obs.sum(axis=1), obs.sum(axis=0))
    i, j = np.indices((k, k))
    w = np.abs(i - j) / (k - 1) if weights == "linear" else ((i - j) / (k - 1)) ** 2
    return 1.0 - (w * obs).sum() / (w * exp).sum()


def _ccc(x, y):
    """Lin's concordance correlation coefficient."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    sxy = np.mean((x - x.mean()) * (y - y.mean()))
    return 2 * sxy / (x.var() + y.var() + (x.mean() - y.mean()) ** 2)


def export_list2_extra_macros(raw_json_path="Results.json", tex_out_path="./metrics_macros.tex",
                              fig_dir=".", csv_dir="."):
    """
    Advisor list 2 – remaining sub-items, computed from Results.json:
      R2.3  histograms of the ground-truth scores (figure) + share of high scores
      R2.4  linear calibration (out-of-sample, leave-one-scenario-out), Lin's CCC, Bland-Altman (figure)
      R2.5  McNemar tests (security and binary functional correctness) with Holm correction,
            Holm-adjusted Wilcoxon p-values, and a linear mixed model
            |error| ~ tool * language + (1 | scenario) for the four LLMs
      R2.7  3x3 functional confusion matrices and linearly weighted Cohen's kappa
      R2.8  security false positives grouped by the CWE category the model reported
      R2.11 Mann-Whitney U test of reasoning length (correct vs. incorrect evaluations), Holm
      R2.12 snippets with the largest overall error per system (CSV for the appendix table)
    Appends its own block to tex_out_path and replaces it on re-run.
    Requires: scipy, statsmodels, matplotlib.
    """
    import statsmodels.formula.api as smf

    with open(raw_json_path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    models = ["ChatGPT", "Claude", "Gemini", "GithubCopilot", "Sonarqube"]
    llms = models[:4]
    experts = ["Human1", "Human2", "Human3"]
    display = {"ChatGPT": "ChatGPT", "Claude": "Claude", "Gemini": "Gemini",
               "GithubCopilot": "GitHub Copilot", "Sonarqube": "SonarQube Cloud"}
    dims = ["readability_score", "understandability_score", "maintainability_score"]
    func_order = ["correct", "partially correct", "buggy"]
    lang_norm = {"java": "java", "cpp": "cpp", "py": "py", "python": "py"}
    tag = lambda m: m[0].lower() + m[1:]
    cwes = lambda x: set(c.upper() for c in re.findall(r"CWE-\d+", str(x), flags=re.IGNORECASE))
    num = lambda v: pd.to_numeric(v, errors="coerce")

    rows = []
    for sid, item in raw.items():
        meta = item["metadata"]
        r = {"sid": sid, "sc": int(sid.split("_")[0]), "lang": lang_norm[sid.split("_")[1].lower()],
             "gt_func": str(meta.get("functional_classification", "")).strip().lower(),
             "gt_vuln": str(meta.get("security_classification", "")).strip().lower() == "vulnerable"}
        for d in dims:
            r[f"gt_{d}"] = num(meta.get(d))
        r["gt_ov"] = float(np.mean([r[f"gt_{d}"] for d in dims]))
        for h in experts:
            r[f"{h}_ov"] = float(np.mean([num(item[h].get(d)) for d in dims]))
        for m in models:
            md = item.get(m, {})
            r[f"{m}_ov"] = float(np.mean([num(md.get(d)) for d in dims]))
            fc = str(md.get("functional_classification", "")).strip().lower()
            sc = str(md.get("security_classification", "")).strip().lower()
            if m == "Sonarqube":
                try:
                    pv = float(sc) < 100.0
                except ValueError:
                    pv = sc == "vulnerable"
                pdef = fc != "clean"
            else:
                pv = sc == "vulnerable"
                pdef = fc in ("partially correct", "buggy")
            r[f"{m}_func"] = fc
            r[f"{m}_vuln"] = pv
            r[f"{m}_def"] = pdef
            r[f"{m}_cwe"] = cwes(md.get("cwe_id", ""))
            r[f"{m}_len"] = len(str(md.get("reasoning", "")))
        rows.append(r)
    d = pd.DataFrame(rows)
    d["gt_def"] = d["gt_func"].isin(["partially correct", "buggy"])
    for m in models:
        d[f"{m}_err"] = (d[f"{m}_ov"] - d["gt_ov"]).abs()
        d[f"{m}_sec_ok"] = d[f"{m}_vuln"] == d["gt_vuln"]
        d[f"{m}_def_ok"] = d[f"{m}_def"] == d["gt_def"]

    out = {}

    # ---- R2.3: histograms of the ground-truth scores ----
    labels = {"readability_score": "Readability", "understandability_score": "Understandability",
              "maintainability_score": "Maintainability"}
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.4), sharey=True)
    for ax, dname in zip(axes, dims):
        ax.hist(d[f"gt_{dname}"], bins=range(0, 105, 5), color="#4E79A7", edgecolor="white")
        ax.set_title(labels[dname])
        ax.set_xlabel("Expert score (mean of three experts)")
        ax.set_xlim(0, 100)
    axes[0].set_ylabel("Number of snippets")
    plt.tight_layout()
    plt.savefig(os.path.join(fig_dir, "10_gt_score_histograms.png"), dpi=200, bbox_inches="tight")
    plt.close()
    for dname, short in zip(dims, ["Read", "Und", "Maint"]):
        out[f"gtAtLeastEighty{short}Pct"] = f"{(d[f'gt_{dname}'] >= 80).mean() * 100:.1f}\\%"

    # ---- R2.4: linear calibration (leave-one-scenario-out), CCC, Bland-Altman ----
    r24 = []
    fig, axes = plt.subplots(2, 3, figsize=(13, 7.5), sharey=True)
    axes = axes.ravel()
    axes[-1].axis("off")
    for ax, m in zip(axes, models):
        pred = np.empty(len(d))
        for s in d["sc"].unique():
            test = d["sc"] == s
            b, a = np.polyfit(d.loc[~test, f"{m}_ov"], d.loc[~test, "gt_ov"], 1)
            pred[test.to_numpy()] = a + b * d.loc[test, f"{m}_ov"]
        lin_mae = float(np.abs(pred - d["gt_ov"]).mean())
        ccc = _ccc(d[f"{m}_ov"], d["gt_ov"])
        diff = d[f"{m}_ov"] - d["gt_ov"]
        mean_pair = (d[f"{m}_ov"] + d["gt_ov"]) / 2
        bias, sd = diff.mean(), diff.std(ddof=1)
        lo, hi = bias - 1.96 * sd, bias + 1.96 * sd
        slope = stats.linregress(mean_pair, diff).slope
        out[f"{tag(m)}LinCalMae"] = f"{lin_mae:.2f}"
        out[f"{tag(m)}Ccc"] = f"{ccc:.3f}"
        out[f"{tag(m)}BaLoaLow"] = f"{lo:+.1f}"
        out[f"{tag(m)}BaLoaHigh"] = f"{hi:+.1f}"
        out[f"{tag(m)}BaSlope"] = f"{slope:+.2f}"
        r24.append({"System": m, "LinCal_MAE": round(lin_mae, 2), "CCC": round(ccc, 3), "Bias": round(bias, 2),
                    "LoA_low": round(lo, 1), "LoA_high": round(hi, 1), "BA_slope": round(slope, 2)})
        ax.scatter(mean_pair, diff, s=8, alpha=0.5, color="#4E79A7")
        ax.axhline(bias, color="#E15759", lw=1.2)
        ax.axhline(lo, color="#E15759", lw=0.8, ls="--")
        ax.axhline(hi, color="#E15759", lw=0.8, ls="--")
        ax.axhline(0, color="grey", lw=0.6)
        ax.set_title(display[m])
        ax.set_xlabel("Mean of system and expert score")
    axes[0].set_ylabel("System minus expert score")
    axes[3].set_ylabel("System minus expert score")
    plt.tight_layout()
    plt.savefig(os.path.join(fig_dir, "11_bland_altman.png"), dpi=200, bbox_inches="tight")
    plt.close()
    pd.DataFrame(r24).to_csv(os.path.join(csv_dir, "r24_calibration_ccc_bland_altman.csv"), index=False)
    llm_lin = [float(out[f"{tag(m)}LinCalMae"]) for m in llms]
    out["llmLinCalMaeMin"], out["llmLinCalMaeMax"] = f"{min(llm_lin):.2f}", f"{max(llm_lin):.2f}"
    gt_naive = float((d["gt_ov"] - d["gt_ov"].mean()).abs().mean())
    out["linCalBelowNaiveModels"] = " and ".join(display[m] for m in models
                                                 if float(out[f"{tag(m)}LinCalMae"]) < gt_naive) or "none"

    # ---- R2.5: McNemar (exact) with Holm; Holm on the Wilcoxon tests; mixed model ----
    tests = []
    for task, col in [("Sec", "sec_ok"), ("Func", "def_ok")]:
        for i in range(len(models)):
            for j in range(i + 1, len(models)):
                a, b = d[f"{models[i]}_{col}"], d[f"{models[j]}_{col}"]
                n01, n10 = int((a & ~b).sum()), int((~a & b).sum())
                p = stats.binomtest(n01, n01 + n10, 0.5).pvalue if (n01 + n10) > 0 else 1.0
                tests.append({"Task": task, "A": models[i], "B": models[j], "only_A_correct": n01,
                              "only_B_correct": n10, "p": p})
    mc = pd.DataFrame(tests)
    mc["p_holm"] = _holm(mc["p"])
    mc.to_csv(os.path.join(csv_dir, "r25_mcnemar_holm.csv"), index=False)
    cap = lambda m: m[0].upper() + m[1:]
    for _, r in mc.iterrows():
        k = f"mc{r['Task']}{cap(r['A'])}{cap(r['B'])}"
        out[f"{k}OnlyA"], out[f"{k}OnlyB"] = str(r["only_A_correct"]), str(r["only_B_correct"])
        out[f"{k}P"] = "$<$0.001" if r["p_holm"] < 0.001 else f"{r['p_holm']:.3f}"
    out["mcnemarTestCount"] = str(len(mc))
    for task in ["Sec", "Func"]:
        sub = mc[mc["Task"] == task]
        sig = sub[sub["p_holm"] < 0.05]
        out[f"mcnemar{task}SigCount"] = str(len(sig))
        out[f"mcnemar{task}PairCount"] = str(len(sub))
    # pairs of LLMs that differ significantly after Holm
    for task in ["Sec", "Func"]:
        sub = mc[(mc["Task"] == task) & mc["A"].isin(llms) & mc["B"].isin(llms)]
        out[f"mcnemar{task}LlmSigCount"] = str(int((sub["p_holm"] < 0.05).sum()))
    w_p = []
    for o in ["Claude", "GithubCopilot", "Sonarqube", "Gemini"]:
        w_p.append(stats.wilcoxon(d["ChatGPT_err"], d[f"{o}_err"]).pvalue)
    for o, p in zip(["Claude", "GithubCopilot", "Sonarqube", "Gemini"], _holm(w_p)):
        out[f"cgVs{o[0].upper() + o[1:]}WilcoxonPHolm"] = _pfmt(p)

    # pooled over the four LLMs: Python minus C++/Java, clustered bootstrap over scenarios
    d["llm_err"] = d[[f"{m}_err" for m in llms]].mean(axis=1)
    p = d.pivot(index="sc", columns="lang", values="llm_err")
    rng = np.random.default_rng(2026)
    draws = [rng.integers(0, len(p), len(p)) for _ in range(5000)]
    for other, L in [("cpp", "Cpp"), ("java", "Java")]:
        diff = (p["py"] - p[other]).to_numpy()
        lo, hi = np.percentile([diff[ix].mean() for ix in draws], [2.5, 97.5])
        out[f"llmPooledPyMinus{L}"] = f"{diff.mean():+.2f}"
        out[f"llmPooledPyMinus{L}ClusterLow"], out[f"llmPooledPyMinus{L}ClusterHigh"] = f"{lo:+.2f}", f"{hi:+.2f}"

    long = pd.concat([pd.DataFrame({"err": d[f"{m}_err"], "tool": m, "lang": d["lang"], "sc": d["sc"]})
                      for m in llms], ignore_index=True)
    full = smf.mixedlm("err ~ C(tool) * C(lang)", long, groups=long["sc"]).fit(reml=False)
    add = smf.mixedlm("err ~ C(tool) + C(lang)", long, groups=long["sc"]).fit(reml=False)
    notool = smf.mixedlm("err ~ C(tool)", long, groups=long["sc"]).fit(reml=False)
    lr_int = 2 * (full.llf - add.llf)
    df_int = len(full.fe_params) - len(add.fe_params)
    p_int = stats.chi2.sf(lr_int, df_int)
    lr_lang = 2 * (add.llf - notool.llf)
    df_lang = len(add.fe_params) - len(notool.fe_params)
    p_lang = stats.chi2.sf(lr_lang, df_lang)
    var_sc = float(full.cov_re.iloc[0, 0])
    icc_sc = var_sc / (var_sc + float(full.scale))
    out["mixedLangChi"] = f"{lr_lang:.2f}"
    out["mixedLangDf"] = str(df_lang)
    out["mixedLangP"] = _pfmt(p_lang)
    out["mixedInterChi"] = f"{lr_int:.2f}"
    out["mixedInterDf"] = str(df_int)
    out["mixedInterP"] = _pfmt(p_int)
    out["mixedScenarioIcc"] = f"{icc_sc:.2f}"
    with open(os.path.join(csv_dir, "r25_mixed_model.txt"), "w", encoding="utf-8") as fh:
        fh.write(str(full.summary()))
        fh.write(f"\n\nLR test language (additive vs tool only): chi2={lr_lang:.3f}, df={df_lang}, p={p_lang:.4g}\n")
        fh.write(f"LR test tool x language interaction: chi2={lr_int:.3f}, df={df_int}, p={p_int:.4g}\n")
        fh.write(f"Scenario variance share (ICC): {icc_sc:.3f}\n")

    # ---- R2.7: 3x3 functional confusion matrices and weighted kappa ----
    cm_rows = []
    for m in llms:
        kw = _weighted_kappa(d["gt_func"], d[f"{m}_func"], func_order, "linear")
        out[f"{tag(m)}FuncWeightedKappa"] = f"{kw:.3f}"
        cm = pd.crosstab(pd.Categorical(d["gt_func"], func_order), pd.Categorical(d[f"{m}_func"], func_order),
                         dropna=False)
        for gi, g in enumerate(func_order):
            for pi, pcls in enumerate(func_order):
                cm_rows.append({"System": m, "GT": g, "Pred": pcls, "Count": int(cm.iloc[gi, pi])})
        # Correct <-> Buggy confusions (the "far" errors)
        far = int(cm.iloc[0, 2] + cm.iloc[2, 0])
        out[f"{tag(m)}FuncFarErrorCount"] = str(far)
        for gi, gname in enumerate(["Correct", "Partial", "Buggy"]):
            for pi, pname in enumerate(["Correct", "Partial", "Buggy"]):
                out[f"{tag(m)}Cm{gname}As{pname}"] = str(int(cm.iloc[gi, pi]))
    kv = [float(out[f"{tag(m)}FuncWeightedKappa"]) for m in llms]
    out["llmFuncWeightedKappaMin"], out["llmFuncWeightedKappaMax"] = f"{min(kv):.2f}", f"{max(kv):.2f}"
    pd.DataFrame(cm_rows).to_csv(os.path.join(csv_dir, "r27_functional_confusion.csv"), index=False)

    # ---- R2.8: security false positives by the CWE category the model reported ----
    fp_rows = []
    safe = d[~d["gt_vuln"]]
    for m in models:
        fp = safe[safe[f"{m}_vuln"]]
        counts = {g: 0 for g in list(_CWE_GROUPS) + ["Other", "None"]}
        for cw in fp[f"{m}_cwe"]:
            if not cw:
                counts["None"] += 1
                continue
            hit = [g for g, codes in _CWE_GROUPS.items() if cw & codes]
            if hit:
                for g in hit:
                    counts[g] += 1
            else:
                counts["Other"] += 1
        fp_rows.append({"System": m, "FP_total": len(fp), **counts})
        for g, c in counts.items():
            out[f"fp{g}{m[0].upper() + m[1:]}"] = str(c)
    pd.DataFrame(fp_rows).to_csv(os.path.join(csv_dir, "r28_false_positives_by_cwe_group.csv"), index=False)

    # ---- R2.11: Mann-Whitney on reasoning length ----
    mw_p, mw_rows = [], []
    for m in llms:
        ok = d[f"{m}_sec_ok"] & d[f"{m}_def_ok"]
        a, b = d.loc[ok, f"{m}_len"], d.loc[~ok, f"{m}_len"]
        res = stats.mannwhitneyu(a, b, alternative="two-sided")
        r_rb = 1 - 2 * res.statistic / (len(a) * len(b))   # positive = correct evaluations had longer reasoning
        mw_p.append(res.pvalue)
        mw_rows.append({"System": m, "n_correct": len(a), "n_incorrect": len(b), "U": res.statistic,
                        "p": res.pvalue, "r_rb": r_rb})
    for row, ph in zip(mw_rows, _holm(mw_p)):
        row["p_holm"] = ph
        t = tag(row["System"])
        out[f"{t}ReasoningMwU"] = f"{row['U']:.0f}"
        out[f"{t}ReasoningMwP"] = "< 0.001" if ph < 0.001 else f"{ph:.3f}"   # table cell: no "="
        out[f"{t}ReasoningMwR"] = f"{row['r_rb']:+.2f}"
    pd.DataFrame(mw_rows).to_csv(os.path.join(csv_dir, "r211_reasoning_mann_whitney.csv"), index=False)
    out["reasoningMwSigCount"] = str(sum(1 for r in mw_rows if r["p_holm"] < 0.05))
    out["reasoningMwMaxAbsR"] = f"{max(abs(r['r_rb']) for r in mw_rows):.2f}"

    # ---- R2.12: largest overall errors per system ----
    top_rows = []
    for m in models:
        top = d.nlargest(3, f"{m}_err")
        for rank, (_, r) in enumerate(top.iterrows()):
            k = f"topErr{m[0].upper() + m[1:]}{['One', 'Two', 'Three'][rank]}"
            out[f"{k}Id"] = r["sid"].replace("_", "\\_")
            out[f"{k}Gt"], out[f"{k}Sys"] = f"{r['gt_ov']:.1f}", f"{r[f'{m}_ov']:.1f}"
            top_rows.append({"System": m, "Snippet": r["sid"], "GT_overall": round(r["gt_ov"], 1),
                             "System_overall": round(r[f"{m}_ov"], 1), "Abs_error": round(r[f"{m}_err"], 1)})
    pd.DataFrame(top_rows).to_csv(os.path.join(csv_dir, "r212_largest_errors.csv"), index=False)

    lines = ["", LIST2_MARKER] + [f"\\providecommand{{\\{k}}}{{}}\\renewcommand{{\\{k}}}{{{v}}}"
                                  for k, v in out.items()]
    existing = ""
    if os.path.exists(tex_out_path):
        with open(tex_out_path, "r", encoding="utf-8") as fh:
            existing = fh.read()
        if LIST2_MARKER in existing:
            existing = existing.split(LIST2_MARKER)[0].rstrip() + "\n"
    with open(tex_out_path, "w", encoding="utf-8") as fh:
        fh.write(existing + "\n".join(lines).strip() + "\n")
    print(f" - Updated {tex_out_path} with list-2 extra macros ({len(out)})")
    return out

if __name__ == '__main__':
    filename = '..\\..\\Results.json'

    # Will fail immediately with FileNotFoundError if file is missing (No dummy data)
    df = load_and_prepare_data(filename)
    generate_all_visualizations(df, output_dir='.')

    # Export full classification matrices & recall CSV tables
    matrices = export_classification_matrices(df, output_dir='.')
    generate_latex_macros(df, matrices["overall"], matrices["by_language"],
                      matrices["macro_by_language"], output_path="./metrics_macros.tex")
    append_advanced_security_macros(matrices["overall"], "./metrics_macros.tex")
    reasoning_len_df = export_reasoning_length_stats_and_macros(
        df=df,
        output_dir='.',
        tex_out_path='./metrics_macros.tex',
    )
    export_chatgpt_vs_copilot_stats_and_macros(df, matrices["overall"], output_dir='.', tex_out_path='./metrics_macros.tex')
    append_language_overall_mae_macros(df, "./metrics_macros.tex")
    export_conclusion_metrics_and_macros(df, output_dir='.', tex_out_path='./metrics_macros.tex')
    export_human_reliability_and_macros(
        raw_json_path=filename,
        output_dir='.',
        tex_out_path='./metrics_macros.tex',
    )
    export_baselines_calibration_and_stats(
        raw_json_path=filename,
        output_dir='.',
        tex_out_path='./metrics_macros.tex',
    )
    export_cwe_category_recall_and_macros(raw_json_path=filename,
                output_dir='.',
                tex_out_path='./metrics_macros.tex')
    export_extra_macros(raw_json_path=filename)

    mae_details = export_mae_by_language_and_criterion(df, output_dir='./')
    print("\nMAE by Language, Model & Criterion:\n", mae_details.to_string(index=False))
    
    export_error_analysis_macros(raw_json_path=filename, tex_out_path='./metrics_macros.tex')
    export_dataset_macros(raw_json_path=filename, tex_out_path='./metrics_macros.tex')
    export_loc_macros(dataset_dir=r"..\\..\\..\\dataset", tex_out_path='./metrics_macros.tex')
    export_clustered_bootstrap_macros(raw_json_path=filename, tex_out_path='./metrics_macros.tex')
    export_list2_extra_macros(raw_json_path=filename, tex_out_path='./metrics_macros.tex', fig_dir='.', csv_dir='.')

    # Save comprehensive summary statistics table
    summary = df.groupby('model')[['overall_err', 'maint_err', 'sec_correct', 'is_overall_correct', 'reasoning_len']].mean()
    summary['sec_correct'] = summary['sec_correct'] * 100
    summary['is_overall_correct'] = summary['is_overall_correct'] * 100
    summary.columns = ['MAE_Overall_Quality', 'MAE_Maintainability', 'Security_Accuracy_Pct', 'Overall_Accuracy_Pct', 'Avg_Reasoning_Chars']

    summary_path = './summary_statistics_thesis.csv'
    summary.to_csv(summary_path)

    print("\n" + "="*50)
    print(" SUCCESS! Master Thesis Unified Pipeline Complete!")
    print("="*50)
    print(f"Charts saved in: .")
    print(f"Summary table saved to: {summary_path}")
    print("\nSummary Statistics:\n", summary)