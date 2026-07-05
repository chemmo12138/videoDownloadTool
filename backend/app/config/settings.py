"""配置管理模块。

基于 JSON 文件持久化的单例配置，默认配置路径 ~/.video_download_tool/config.json。
"""
import json
import logging
from pathlib import Path
from typing import Any

from app.models.schemas import SettingsModel

logger = logging.getLogger(__name__)


class Settings:
    """配置管理单例，JSON 文件持久化。

    首次实例化时从磁盘加载配置文件，若不存在则使用默认值。
    通过 update() 修改配置会自动写回磁盘。
    """

    _instance: "Settings | None" = None
    _config_path: Path = Path.home() / ".video_download_tool" / "config.json"

    def __new__(cls) -> "Settings":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._data = cls._load()
            logger.info("配置已加载: %s", cls._config_path)
        return cls._instance

    @classmethod
    def _load(cls) -> SettingsModel:
        """从磁盘加载配置，文件不存在或解析失败时回退默认值。"""
        if cls._config_path.exists():
            try:
                with open(cls._config_path, "r", encoding="utf-8") as f:
                    return SettingsModel(**json.load(f))
            except Exception as e:
                logger.warning("配置文件加载失败，使用默认值: %s", e)
        return SettingsModel()

    @classmethod
    def set_config_path(cls, path: str | Path) -> None:
        """自定义配置文件路径（需在首次实例化前调用）。"""
        cls._config_path = Path(path)

    @property
    def data(self) -> SettingsModel:
        return self._data

    def update(self, **kwargs: Any) -> SettingsModel:
        """更新配置字段并持久化，返回更新后的完整配置。"""
        updated = self._data.model_copy(update=kwargs)
        self._data = updated
        self._save()
        logger.info("配置已更新并保存")
        return updated

    def replace(self, model: SettingsModel) -> SettingsModel:
        """用完整 SettingsModel 替换当前配置并持久化。"""
        self._data = model
        self._save()
        logger.info("配置已整体替换并保存")
        return self._data

    def _save(self) -> None:
        """将当前配置写回磁盘。"""
        self._config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._config_path, "w", encoding="utf-8") as f:
            f.write(self._data.model_dump_json(indent=2))

    # —— 便捷属性，便于 Core/Service 层直接访问 ——
    @property
    def save_path(self) -> str:
        return self._data.save_path

    @property
    def filename_template(self) -> str:
        return self._data.filename_template

    @property
    def max_concurrent(self) -> int:
        return self._data.max_concurrent

    @property
    def max_retries(self) -> int:
        return self._data.max_retries

    @property
    def retry_interval(self) -> float:
        return self._data.retry_interval

    @property
    def proxy(self):
        return self._data.proxy
