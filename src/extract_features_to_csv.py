"""
批次萃取 URL 特徵至 CSV 檔案（train / valid / test）
會輸出完整 56 項特徵（含原期中 17 項基礎特徵 + 期末 39 項優化特徵）
"""

import os
import sys
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.features import extract_features


def convert_dataset_to_features(input_csv: str, output_csv: str) -> pd.DataFrame:
    print(f"正在處理：{input_csv} -> 轉換為優化特徵表...")
    df = pd.read_csv(input_csv)

    feature_list = [extract_features(url) for url in df["url"]]
    features_df = pd.DataFrame(feature_list)

    # 保留原始 url 與 label
    features_df.insert(0, "url", df["url"].values)
    features_df["label"] = df["label"].values

    os.makedirs(os.path.dirname(output_csv), exist_ok=True)
    features_df.to_csv(output_csv, index=False)
    print(f"✅ 已成功輸出至：{output_csv} (共 {len(features_df)} 筆, {len(feature_list[0])} 項特徵)")
    return features_df


if __name__ == "__main__":
    convert_dataset_to_features(
        str(BASE_DIR / "data/processed/train.csv"),
        str(BASE_DIR / "data/processed/train_features.csv"),
    )
    convert_dataset_to_features(
        str(BASE_DIR / "data/processed/valid.csv"),
        str(BASE_DIR / "data/processed/valid_features.csv"),
    )
    convert_dataset_to_features(
        str(BASE_DIR / "data/processed/test.csv"),
        str(BASE_DIR / "data/processed/test_features.csv"),
    )
    print("\n🎉 所有資料集優化特徵表轉換全部完成！")
