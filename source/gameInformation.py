def read_game_information(obj, fallback_nodes, logger):
    """三层回退读取 GameInformation，不依赖 check_read 关键字参数。"""
    errors = []

    # 方式 1：尝试对象自带类型树（不传任何额外参数）
    try:
        logger.info("GameInformation: 尝试对象自带类型树")
        return obj.read_typetree()
    except Exception as e:
        errors.append(f"自带类型树: {e}")
        logger.warning(f"自带类型树读取失败: {e}")

    # 方式 2：回退外部 typetree.json（只传 nodes，位置参数）
    if fallback_nodes is not None:
        try:
            logger.info("GameInformation: 回退外部 typetree")
            return obj.read_typetree(fallback_nodes)
        except Exception as e:
            errors.append(f"外部 typetree: {e}")
            logger.warning(f"外部 typetree 读取失败: {e}")

    # 方式 3：外部 typetree + wrap=True（兼容某些版本的第二个位置参数含义）
    if fallback_nodes is not None:
        try:
            logger.info("GameInformation: 回退外部 typetree（wrap 模式）")
            return obj.read_typetree(fallback_nodes, True)
        except Exception as e:
            errors.append(f"外部 typetree wrap: {e}")
            logger.warning(f"外部 typetree wrap 读取失败: {e}")

    raise RuntimeError(f"所有读取方式均失败: {'; '.join(errors)}")
