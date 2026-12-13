"""Default names and undo labels are shown in the current language."""

from __future__ import annotations

import pytest

from meshsketch_studio.services.i18n import Translator
from meshsketch_studio.services.naming import display_name


@pytest.fixture(params=["zh", "en"])
def tr(request):
    return Translator(request.param)


def test_neutral_defaults_in_chinese() -> None:
    tr = Translator("zh")
    assert display_name(tr, "Mesh") == "网格"
    assert display_name(tr, "Mesh 2") == "网格 2"
    assert display_name(tr, "Circle") == "圆"
    assert display_name(tr, "Rect") == "矩形"
    assert display_name(tr, "Arrow") == "箭头"
    assert display_name(tr, "Layout 1") == "布局 1"
    assert display_name(tr, "Layout 1 copy") == "布局 1 副本"
    assert display_name(tr, "Layout 1 copy 2") == "布局 1 副本 2"
    assert display_name(tr, "Untitled") == "未命名"
    assert display_name(tr, "Highlight 1") == "高亮组 1"
    assert display_name(tr, "Layer 3") == "图层 3"
    assert display_name(tr, "平板 / 背景") == "平板 / 背景"
    assert display_name(tr, "高亮 - 矩形组件") == "高亮：矩形组件"


def test_defaults_written_in_chinese_show_in_english() -> None:
    tr = Translator("en")
    assert display_name(tr, "Mesh") == "Mesh"
    assert display_name(tr, "Circle") == "Circle"
    assert display_name(tr, "Layout 1") == "Layout 1"
    assert display_name(tr, "高亮组 1") == "Highlight group 1"
    assert display_name(tr, "高亮：矩形组件") == "Highlight: 矩形组件"
    assert display_name(tr, "Highlight - Rect") == "Highlight: Rectangle"
    assert display_name(tr, "图层 2") == "Layer 2"
    assert display_name(tr, "平板 / 背景") == "Plate / background"
    assert display_name(tr, "网格线") == "Grid lines"


def test_names_written_by_older_versions() -> None:
    zh, en = Translator("zh"), Translator("en")
    # the shape-owned group used to be named with a colon, which the name
    # sanitiser turned into an underscore
    for stored in ("高亮组_Rect", "Highlight group_Rect", "Highlight - Rect"):
        assert display_name(zh, stored) == "高亮：矩形"
        assert display_name(en, stored) == "Highlight: Rectangle"
    # when the shape itself carries a Chinese name, that name is the user's
    assert display_name(en, "高亮：矩形") == "Highlight: 矩形"
    # "highlight the selection" used to name its group in the active language
    assert display_name(zh, "高亮 1") == "高亮组 1"
    assert display_name(en, "高亮 1") == "Highlight group 1"
    assert display_name(en, "Highlight 2") == "Highlight group 2"
    # a bare "高亮" is a name someone chose; it is left alone
    assert display_name(en, "高亮") == "高亮"


def test_a_name_the_user_typed_is_left_alone(tr) -> None:
    for name in ("安装平板网格", "My mesh", "Circle of life", "", "网格 (20×15)"):
        assert display_name(tr, name) == name


def test_every_translation_key_exists_in_both_languages() -> None:
    from meshsketch_studio.services.i18n import TRANSLATIONS

    zh, en = set(TRANSLATIONS["zh"]), set(TRANSLATIONS["en"])
    assert zh == en


def test_undo_labels_are_translated() -> None:
    zh, en = Translator("zh"), Translator("en")
    assert zh.undo_label("Move") == "移动"
    assert zh.undo_label("Mesh style") == "网格样式"
    assert zh.undo_label("Create circle") == "创建圆"
    assert zh.undo_label("Add arrow") == "添加箭头"
    assert zh.undo_label("Style sketch") == "样式 草图"
    assert en.undo_label("Move") == "Move"
    assert en.undo_label("Create circle") == "Create Circle"
    # an action text that already carries the verb is not repeated
    assert en.undo_label("Align hcenter") == "Align horizontal centre"
    assert zh.undo_label("Mirror x") == "水平镜像"
    # anything unknown is shown as it is
    assert zh.undo_label("something else") == "something else"
    assert zh.undo_label("") == ""
