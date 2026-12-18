import json
import os
import sys
from UnityPy import Environment
import zipfile
from io import BytesIO
from log import init_console_logger
import logging
from UnityPy.helpers import TypeTreeHelper
from UnityPy.exceptions import TypeTreeError

# 关闭 C 加速，获取更清晰的错误定位（可选，但建议在调试时开启）
# TypeTreeHelper.read_typetree_boost = False

DEBUG = False

def read_game_information(obj, fallback_nodes, logger):
    """优先使用对象自带类型树，失败时回退到外部 typetree。"""
    # 1. 尝试使用对象自带的类型树
    if obj.serialized_type and obj.serialized_type.node:
        try:
            logger.info("GameInformation: 使用对象自带类型树读取")
            return obj.read_typetree(check_read=True)
        except Exception as e:
            logger.warning(f"自带类型树读取失败，将回退到外部 typetree: {e}")

    # 2. 回退到外部 typetree.json
    if fallback_nodes is None:
        raise TypeTreeError("GameInformation 缺少类型树，且 typetree.json 中无对应定义")

    try:
        logger.info("GameInformation: 使用外部 typetree 读取")
        return obj.read_typetree(fallback_nodes, check_read=True)
    except Exception as e:
        # 读取失败时给出诊断信息
        raw_len = len(obj.get_raw_data()) if hasattr(obj, "get_raw_data") else "unknown"
        logger.error(
            f"GameInformation 解析失败。对象 raw 数据长度: {raw_len}，"
            f"外部 typetree 节点数: {len(fallback_nodes) if isinstance(fallback_nodes, list) else 'N/A'}。"
            f"错误: {e}"
        )
        raise


def run(path, logger):
    Tips = None
    GameInformation = None
    Collections = None
    with open("typetree.json") as f:
        typetree = json.load(f)

    env = Environment()
    with zipfile.ZipFile(path) as apk:
        if "assets/bin/Data/data.unity3d" in apk.NameToInfo:
            with apk.open("assets/bin/Data/data.unity3d") as f:
                env.load_file(BytesIO(f.read()), name="assets/bin/Data/data.unity3d")
        else:
            with apk.open("assets/bin/Data/globalgamemanagers.assets") as f:
                env.load_file(BytesIO(f.read()), name="assets/bin/Data/globalgamemanagers.assets")
            with apk.open("assets/bin/Data/level0") as f:
                env.load_file(BytesIO(f.read()))

    game_info_candidates = []
    for obj in env.objects:
        if obj.type.name != "MonoBehaviour":
            continue
        data = obj.read()
        try:
            script = data.m_Script.get_obj()
            if script is None:
                continue
            script_name = script.read().name
        except Exception:
            continue

        if script_name == "GameInformation":
            game_info_candidates.append(obj)
        elif script_name == "GetCollectionControl":
            Collections = obj.read_typetree(typetree["GetCollectionControl"], True)
        elif script_name == "TipsProvider":
            Tips = obj.read_typetree(typetree["TipsProvider"], True)

    if not game_info_candidates:
        raise RuntimeError("未找到任何 GameInformation 对象")

    # 如果存在多个候选对象，逐一尝试，记录诊断信息
    last_error = None
    for idx, obj in enumerate(game_info_candidates):
        try:
            GameInformation = read_game_information(obj, typetree.get("GameInformation"), logger)
            logger.info(f"成功读取 GameInformation（候选 {idx + 1}/{len(game_info_candidates)}）")
            break
        except Exception as e:
            last_error = e
            logger.warning(f"候选 {idx + 1} 读取失败: {e}")

    if GameInformation is None:
        raise RuntimeError(f"所有 GameInformation 候选对象均解析失败，最后一个错误: {last_error}")

    # 以下为原有数据处理逻辑，保持不变
    difficulty = []
    table = []
    for key, songs in GameInformation["song"].items():
        if key == "otherSongs":
            continue
        for song in songs:
            if len(song["difficulty"]) == 5:
                song["difficulty"].pop()
            if song["difficulty"][-1] == 0.0:
                song["difficulty"].pop()
                song["charter"].pop()
            for i in range(len(song["difficulty"])):
                song["difficulty"][i] = str(round(song["difficulty"][i], 1))
            song["songsId"] = song["songsId"][:-2]
            difficulty.append([song["songsId"]] + song["difficulty"])
            table.append((song["songsId"], song["songsName"], song["composer"], song["illustrator"], *song["charter"]))

    logger.info(difficulty)
    logger.info(table)

    with open("info/difficulty.tsv", "w", encoding="utf8") as f:
        for item in difficulty:
            f.write("\t".join(map(str, item)))
            f.write("\n")

    with open("info/info.tsv", "w", encoding="utf8") as f:
        for item in table:
            f.write("\t".join(item))
            f.write("\n")

    single = []
    illustration = []
    for key in GameInformation["keyStore"]:
        if key["kindOfKey"] == 0:
            single.append(key["keyName"])
        elif key["kindOfKey"] == 2 and key["keyName"] != "Introduction" and key["keyName"] not in single:
            illustration.append(key["keyName"])

    with open("info/single.txt", "w", encoding="utf8") as f:
        for item in single:
            f.write("%s\n" % item)

    with open("info/illustration.txt", "w", encoding="utf8") as f:
        for item in illustration:
            f.write("%s\n" % item)
    logger.info(single)
    logger.info(illustration)

    D = {}
    for item in Collections.collectionItems:
        if item.key in D:
            D[item.key][1] = item.subIndex
        else:
            D[item.key] = [item.multiLanguageTitle.chinese, item.subIndex]

    with open("info/collection.tsv", "w", encoding="utf8") as f:
        for key, value in D.items():
            f.write("%s\t%s\t%s\n" % (key, value[0], value[1]))

    with open("info/avatar.txt", "w", encoding="utf8") as avatar:
        with open("info/tmp.tsv", "w", encoding="utf8") as tmp:
            for item in Collections.avatars:
                avatar.write(item.name)
                avatar.write("\n")
                tmp.write("%s\t%s\n" % (item.name, item.addressableKey[7:]))

    with open("info/tips.txt", "w", encoding="utf8") as f:
        for tip in Tips.tips[0].tips:
            f.write(tip)
            f.write("\n")


if __name__ == "__main__":
    if len(sys.argv) == 1 and os.path.isdir("/data/"):
        import subprocess
        r = subprocess.run("pm path com.PigeonGames.Phigros", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, shell=True)
        file_path = r.stdout[8:-1].decode()
    else:
        file_path = sys.argv[1]
    if not os.path.isdir("info"):
        os.mkdir("info")
    run(file_path, init_console_logger())
