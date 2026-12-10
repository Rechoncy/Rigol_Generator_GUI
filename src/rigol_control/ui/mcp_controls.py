"""Structured views of the controls owned by one device-center panel."""
from __future__ import annotations

import math
from enum import Enum
from uuid import uuid4

from PyQt6.QtCore import QItemSelectionModel, QModelIndex, Qt
from PyQt6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QLabel,
    QLineEdit, QPlainTextEdit, QProgressBar, QPushButton, QRadioButton, QSpinBox,
    QTableView, QTabWidget, QTextEdit, QWidget,
)

from ..units import to_base
from .device_windows import CheckableComboBox, UnitValueWidget
from .waveform import WaveformPlot


def reference(widget):
    # Widget identity survives reordering. Replaced rows, tabs and windows get new IDs.
    value = widget.property("mcpControlRef")
    if not value:
        value = uuid4().hex
        widget.setProperty("mcpControlRef", value)
    return value


def controls(root):
    """Only public controls on the currently selected page, never child dialogs or Qt internals."""
    def visit(widget):
        if widget is not root and (widget.isWindow() or not widget.isVisibleTo(root)):
            return
        if isinstance(widget, QTabWidget):
            yield widget
            if widget.currentWidget() is not None:
                yield from visit(widget.currentWidget())
        elif isinstance(widget, (UnitValueWidget, QComboBox, QSpinBox, QDoubleSpinBox, QCheckBox,
                                 QRadioButton, QPushButton, QLineEdit, QTableView, QPlainTextEdit,
                                 QTextEdit, QLabel, QProgressBar, WaveformPlot)):
            yield widget
        else:
            for child in widget.children():
                if isinstance(child, QWidget):
                    yield from visit(child)
    return visit(root)


def _label(widget):
    child = widget
    parent = child.parentWidget()
    while parent is not None:
        layout = parent.layout()
        if layout is not None:
            for form in (layout, *layout.findChildren(QFormLayout)):
                if isinstance(form, QFormLayout):
                    label = form.labelForField(child)
                    if isinstance(label, QLabel):
                        return label.text()
        if parent.isWindow():
            break
        child, parent = parent, parent.parentWidget()
    return widget.accessibleName() or widget.toolTip()


def _data(value):
    if isinstance(value, Enum):
        return value.value
    return value if isinstance(value, (str, int, float, bool)) else None


def _current_cell(table):
    index = table.currentIndex()
    return {"row": index.row(), "column": index.column()} if index.isValid() else None


def _waveform_info(plot):
    return {"channel_names": list(plot.channel_names), "sample_rate_hz": plot.sample_rate_hz,
            "visible_samples": plot.visible_samples, "retained_samples": plot.displayed_samples,
            "first_visible_index": plot.first_sample_index + plot.displayed_samples - plot.visible_samples,
            "seconds_per_division": plot.seconds_per_division, "volts_per_division": plot.volts_per_division,
            "voltage_center_v": plot.voltage_center_v}


def describe(widget, names):
    out = {"ref": reference(widget), "enabled": widget.isEnabled(),
           "key": widget.property("deviceParameterKey") or names.get(widget, "")}
    if isinstance(widget, (QPushButton, QCheckBox, QRadioButton)):
        out.update(kind="button", label=widget.text(), checkable=widget.isCheckable())
        if widget.isCheckable():
            out["checked"] = widget.isChecked()
    elif isinstance(widget, QLabel):
        out.update(kind="display", text=widget.text()[:1024])
    elif isinstance(widget, QProgressBar):
        out.update(kind="progress", value=widget.value(), maximum=widget.maximum())
    elif isinstance(widget, UnitValueWidget):
        out.update(kind="quantity", value=widget.display_value(), unit=widget.current_unit(),
                   minimum=widget.spin.minimum(), maximum=widget.spin.maximum(),
                   units=[widget.unit_combo.itemData(i) for i in range(widget.unit_combo.count())])
    elif isinstance(widget, QComboBox):
        out.update(kind="choice", value=widget.currentText(), index=widget.currentIndex(),
                   editable=widget.isEditable(), choices=[
                       {"index": i, "text": widget.itemText(i), "data": _data(widget.itemData(i))}
                       for i in range(widget.count())])
        if isinstance(widget, CheckableComboBox):
            out.update(kind="multiple_choice", checked=list(widget.checked_data()))
    elif isinstance(widget, (QSpinBox, QDoubleSpinBox)):
        out.update(kind="number", value=widget.value(), minimum=widget.minimum(),
                   maximum=widget.maximum(), unit=widget.suffix().strip())
    elif isinstance(widget, QTabWidget):
        out.update(kind="tabs", index=widget.currentIndex(),
                   choices=[widget.tabText(i) for i in range(widget.count())])
    elif isinstance(widget, QTableView):
        model = widget.model()
        out.update(kind="table", rows=model.rowCount(), columns=model.columnCount(),
                   current_cell=_current_cell(widget), selection_mode=widget.selectionMode().name,
                   headers=[model.headerData(i, Qt.Orientation.Horizontal) for i in range(model.columnCount())])
    elif isinstance(widget, WaveformPlot):
        out.update(kind="waveform", **_waveform_info(widget))
    elif isinstance(widget, QLineEdit):
        out.update(kind="text", value=widget.text()[:1024], read_only=widget.isReadOnly())
    elif isinstance(widget, (QPlainTextEdit, QTextEdit)):
        out.update(kind="text", value=widget.toPlainText()[-1024:], read_only=widget.isReadOnly())
    if "label" not in out and not isinstance(widget, QLabel):
        out["label"] = _label(widget)
    if widget.toolTip():
        out["hint"] = widget.toolTip()[:512]
    return out


def _integer(value, maximum):
    if type(value) is not int or not 0 <= value < maximum:
        raise ValueError(f"需要 0 至 {maximum - 1} 之间的整数索引")
    return value


def _number(value, low, high, *, integer=False):
    if (type(value) not in (int, float) or not math.isfinite(value) or
            (integer and type(value) is not int) or not low <= value <= high):
        raise ValueError(f"数值必须在 {low} 至 {high} 之间")
    return value


def _choice(widget, value):
    if type(value) is int:
        index = _integer(value, widget.count())
    else:
        indices = [i for i in range(widget.count()) if isinstance(value, str) and
                   value in (widget.itemText(i), _data(widget.itemData(i)))]
        if len(indices) != 1:
            raise ValueError("选项不存在或名称重复，请核对列表并使用准确索引")
        index = indices[0]
    if not widget.model().flags(widget.model().index(index, widget.modelColumn())) & Qt.ItemFlag.ItemIsEnabled:
        raise ValueError("此选项当前不可用")
    return index


def set_value(widget, value):
    if isinstance(widget, UnitValueWidget):
        if not isinstance(value, dict) or set(value) != {"value", "unit"}:
            raise ValueError('带单位的值使用 {"value": 200, "unit": "mVpp"}')
        index = _choice(widget.unit_combo, value["unit"])
        unit = widget.unit_combo.itemData(index)
        number = _number(value["value"], -float("inf"), float("inf"))
        base = to_base(number, widget.family, unit)
        _number(base, widget.minimum_base, widget.maximum_base)
        widget.set_unit(unit)
        widget.setValue(base)
    elif isinstance(widget, CheckableComboBox):
        if not isinstance(value, list):
            raise ValueError("多选端口需要一个选项列表")
        indices = {_choice(widget, v) for v in value}
        for i in range(widget.count()):
            state = Qt.CheckState.Checked if i in indices else Qt.CheckState.Unchecked
            widget.setItemData(i, state, Qt.ItemDataRole.CheckStateRole)
        widget._refresh_summary()
        widget.checkedItemsChanged.emit()
    elif isinstance(widget, QComboBox):
        if (isinstance(value, dict) and set(value) == {"text"} and isinstance(value["text"], str)
                and widget.isEditable() and not widget.lineEdit().isReadOnly()):
            widget.setEditText(value["text"])
        else:
            widget.setCurrentIndex(_choice(widget, value))
    elif isinstance(widget, QTabWidget):
        if isinstance(value, str):
            matches = [i for i in range(widget.count()) if widget.tabText(i) == value]
            if len(matches) != 1:
                raise ValueError("标签页不存在或同名，请使用索引")
            value = matches[0]
        index = _integer(value, widget.count())
        if not widget.isTabEnabled(index) or not widget.isTabVisible(index):
            raise ValueError("标签页当前不可用")
        widget.setCurrentIndex(index)
    elif isinstance(widget, (QCheckBox, QRadioButton)):
        if type(value) is not bool:
            raise ValueError("开关值需要 true 或 false")
        if widget.isChecked() != value:
            widget.click()
    elif isinstance(widget, (QSpinBox, QDoubleSpinBox)) and not widget.isReadOnly():
        widget.setValue(_number(value, widget.minimum(), widget.maximum(), integer=isinstance(widget, QSpinBox)))
    elif isinstance(widget, (QLineEdit, QPlainTextEdit, QTextEdit)) and not widget.isReadOnly():
        if not isinstance(value, str):
            raise ValueError("文本字段需要字符串")
        if isinstance(widget, QLineEdit):
            if len(value) > widget.maxLength():
                raise ValueError("文本超过字段上限")
            widget.setText(value)
            widget.editingFinished.emit()
        else:
            widget.setPlainText(value)
    else:
        raise ValueError("此控件不支持设置值")


def table_action(table, operation, values):
    if not isinstance(table, QTableView) or not isinstance(values, list) or len(values) > 2000:
        raise ValueError("表格操作需要最多 2000 项的列表")
    model = table.model()
    if operation == "select_rows":
        rows = [_integer(row, model.rowCount()) for row in values]
        mode = table.selectionMode()
        if mode == QAbstractItemView.SelectionMode.NoSelection:
            raise ValueError("此表格不支持选行")
        if mode == QAbstractItemView.SelectionMode.SingleSelection and len(set(rows)) > 1:
            raise ValueError("此表格只允许选中一行")
        selection = table.selectionModel()
        selection.clear()
        if not rows:
            return
        selection.setCurrentIndex(model.index(rows[0], 0), QItemSelectionModel.SelectionFlag.NoUpdate)
        for row in rows:
            selection.select(model.index(row, 0), QItemSelectionModel.SelectionFlag.Select |
                             QItemSelectionModel.SelectionFlag.Rows)
        return
    if table.editTriggers() == QAbstractItemView.EditTrigger.NoEditTriggers:
        raise ValueError("此表格为只读")
    changes = []
    for cell in values:
        if not isinstance(cell, dict) or set(cell) != {"row", "column", "value"}:
            raise ValueError("单元格需要 row、column 和 value")
        index = model.index(_integer(cell["row"], model.rowCount()), _integer(cell["column"], model.columnCount()))
        flags = model.flags(index)
        if not flags & Qt.ItemFlag.ItemIsEnabled:
            raise ValueError("单元格当前不可用")
        value = cell["value"]
        if type(value) is bool and flags & Qt.ItemFlag.ItemIsUserCheckable:
            changes.append((index, Qt.CheckState.Checked.value if value else Qt.CheckState.Unchecked.value,
                            Qt.ItemDataRole.CheckStateRole))
        elif isinstance(value, str) and flags & Qt.ItemFlag.ItemIsEditable:
            changes.append((index, value, Qt.ItemDataRole.EditRole))
        else:
            raise ValueError("单元格只读或值类型不匹配")
    for index, value, role in changes:
        if not model.setData(index, value, role):
            raise RuntimeError("表格未接受编辑，请重新读取点表")


def detail(widget, offset, limit):
    if isinstance(widget, WaveformPlot):
        data = widget.visible_dataset(offset, limit)
        return {"kind": "waveform", **_waveform_info(widget), "offset": offset,
                "first_sample_index": data.first_sample_index, "sample_count": data.sample_count,
                "samples": data.samples}
    if isinstance(widget, QTableView):
        model = widget.model()
        rows = []
        selected_rows = []
        for row in range(offset, min(offset + limit, model.rowCount())):
            if widget.selectionModel().rowIntersectsSelection(row, QModelIndex()):
                selected_rows.append(row)
            cells = []
            for col in range(model.columnCount()):
                index = model.index(row, col)
                cell = {"text": model.data(index), "editable": bool(model.flags(index) & Qt.ItemFlag.ItemIsEditable
                        and widget.editTriggers() != QAbstractItemView.EditTrigger.NoEditTriggers)}
                checked = model.data(index, Qt.ItemDataRole.CheckStateRole)
                if checked is not None:
                    cell["checked"] = _data(checked) == Qt.CheckState.Checked.value
                cells.append(cell)
            rows.append(cells)
        return {"first_row": offset, "row_count": model.rowCount(), "rows": rows,
                "current_cell": _current_cell(widget), "selected_rows": selected_rows,
                "headers": [model.headerData(i, Qt.Orientation.Horizontal) for i in range(model.columnCount())]}
    if isinstance(widget, (QLineEdit, QLabel)):
        content = widget.text()
    elif isinstance(widget, (QPlainTextEdit, QTextEdit)):
        content = widget.toPlainText()
    else:
        raise ValueError("请选择波形、表格、文本框或状态文字")
    return {"offset": offset, "length": len(content), "text": content[offset:offset + limit]}
