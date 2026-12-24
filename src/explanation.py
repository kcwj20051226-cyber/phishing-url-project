"""Local tree contributions in raw margin units, separate from final probabilities."""
LABELS = dict(zip(
    "url_length domain_length subdomain_count dot_count dash_count question_count equal_count at_count digit_ratio special_char_ratio has_ip has_https has_login_word has_verify_word has_secure_word has_account_word has_update_word path_length path_depth query_length query_param_count fragment_length slash_count underscore_count percent_count tilde_count dot_in_path_count dash_in_domain digit_count_domain digit_ratio_domain digit_count_path domain_to_url_ratio path_to_url_ratio letter_ratio non_ascii_ratio has_www url_entropy domain_entropy path_entropy token_count max_token_length avg_token_length has_hex_token has_double_slash_redirect has_punycode tld_length is_common_tld is_trusted_tld is_suspicious_tld has_free_host has_shortener has_script_ext has_html_ext suspicious_keyword_count brand_impersonation is_whitelisted_domain".split(),
    "網址長度 網域長度 子網域數 點號數 連字號數 問號數 等號數 @符號數 數字比例 特殊字元比例 使用IP 使用HTTPS 含login 含verify 含secure 含account 含update 路徑長度 路徑深度 查詢長度 參數數量 片段長度 斜線數 底線數 百分號數 波浪號數 路徑點號數 網域連字號數 網域數字數 網域數字比例 路徑數字數 網域占比 路徑占比 字母比例 非ASCII比例 含www 網址字元熵 網域字元熵 路徑字元熵 詞元數 最長詞元長度 平均詞元長度 含十六進位字串 雙斜線跳轉 含Punycode 頂級網域長度 常見頂級網域 信任頂級網域 可疑頂級網域 免費託管 短網址 腳本副檔名 HTML副檔名 可疑關鍵字數 品牌偽裝 白名單網域".split(), strict=True))


def explain_tree(tree, frame):
    values = tree.booster_.predict(frame, pred_contrib=True, num_threads=1)[0][:-1]
    ranked = sorted(zip(values, frame.columns), reverse=True)
    parts = []
    for weight, key in ranked[:3]:
        if weight <= 0.005:
            break
        value = frame[key].iloc[0] or 0
        display = f"{value:.1%}" if key.endswith("_ratio") else f"{value:.3g}"
        parts.append(f"{LABELS.get(key,key)} {display}（+{weight:.2f}）")
    if not parts:
        return []
    return ["LightGBM 中推高風險的特徵：" + "、".join(parts) +
            "。括號是該模型的原始分數貢獻，並非百分比或網站詐騙的證據。"]
