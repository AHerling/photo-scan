"""Factory mapping SANE OptionDescriptors to Qt widgets — milestone 2.

  BOOL                 -> QComboBox ("--", yes, no and "auto" when allowed)
  enum list constraint -> QComboBox
  RANGE constraint     -> QSlider + QSpinBox
  INTEGER/WORD         -> QSpinBox
  FLOAT                -> QDoubleSpinBox
  STRING               -> QLineEdit
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QLineEdit,
    QSlider,
    QSpinBox,
    QWidget,
)

from scan_gui.models import OptionConstraint, OptionDescriptor, OptionType

# A slider is only worth it for small integer ranges.
_SLIDER_MAX_SPAN = 1000

# The smallest value a QSpinBox can hold.
_INT_MIN = -(2**31)


class OptionWidget(QWidget):
    """Base class for the editor of a single option."""

    def __init__(self, descriptor: OptionDescriptor, parent=None):
        super().__init__(parent)
        self.descriptor = descriptor
        self._editor: QWidget | None = None
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)

    def _install(self, *widgets: QWidget) -> None:
        for widget in widgets:
            self._layout.addWidget(widget)
        self._layout.addStretch(1)

    def value(self) -> str:
        """The current value as scanimage expects it."""
        raise NotImplementedError

    def set_value(self, value: str) -> None:
        """Apply a value; unknown values are ignored."""
        raise NotImplementedError


class ListOptionWidget(OptionWidget):
    """An option restricted to a fixed set of values, "--" meaning unset."""

    def __init__(self, descriptor: OptionDescriptor, parent=None):
        super().__init__(descriptor, parent)
        self._combo = QComboBox()
        self._combo.addItem("--", "")
        for choice in self._choices():
            self._combo.addItem(choice, choice)
        self._install(self._combo)
        self._editor = self._combo

    def _choices(self) -> list[str]:
        return self.descriptor.choices

    def value(self) -> str:
        data = self._combo.currentData()
        if data == "":
            return ""
        return self._combo.currentText()

    def set_value(self, value: str) -> None:
        if value is None or value == "":
            self._combo.setCurrentIndex(0)
            return
        index = self._combo.findText(value)
        if index >= 0:
            self._combo.setCurrentIndex(index)
            return
        index = self._combo.findData(value)
        if index >= 0:
            self._combo.setCurrentIndex(index)


class BoolOptionWidget(ListOptionWidget):
    """A yes/no option, with an extra "auto" choice when allowed.

    A check box could not tell "no" from "not set", so this is a drop-down.
    """

    def _choices(self) -> list[str]:
        return self.descriptor.choices or ["yes", "no"]


class RangeOptionWidget(OptionWidget):
    """A numeric option bounded by a minimum and a maximum.

    The spin box reaches one step below the real minimum. That extra position
    is shown as "--" and means "not set", so every real value, the minimum
    included, can be picked.
    """

    def __init__(self, descriptor: OptionDescriptor, parent=None):
        super().__init__(descriptor, parent)
        _, low, high, step = descriptor.constraint
        self._is_float = descriptor.type == OptionType.FLOAT
        self._slider: QSlider | None = None

        if self._is_float:
            self._low = low
            single_step = step or 0.1
            self._spin = QDoubleSpinBox()
            self._spin.setDecimals(2)
            self._spin.setRange(low - single_step, high)
        else:
            self._low = int(low)
            single_step = max(1, int(step))
            self._spin = QSpinBox()
            self._spin.setRange(max(_INT_MIN, self._low - single_step), int(high))
        self._spin.setSingleStep(single_step)
        self._spin.setSpecialValueText("--")
        self._spin.editingFinished.connect(self._snap_to_minimum)

        if not self._is_float and step == 1 and (high - low) <= _SLIDER_MAX_SPAN:
            self._slider = QSlider(Qt.Orientation.Horizontal)
            self._slider.setRange(self._spin.minimum(), self._spin.maximum())
            self._slider.valueChanged.connect(self._spin.setValue)
            self._spin.valueChanged.connect(self._slider.setValue)
            self._install(self._slider, self._spin)
        else:
            self._install(self._spin)
        self._editor = self._spin
        self._set_blank()

    def _set_blank(self) -> None:
        self._spin.setValue(self._spin.minimum())

    def _snap_to_minimum(self) -> None:
        """Correct a typed value that fell between "--" and the minimum."""
        if self._spin.minimum() < self._spin.value() < self._low:
            self._spin.setValue(self._low)

    def value(self) -> str:
        if self._spin.value() == self._spin.minimum():
            return ""
        number = max(self._spin.value(), self._low)
        return f"{number:g}" if self._is_float else str(number)

    def set_value(self, value: str) -> None:
        try:
            number = float(value)
        except (TypeError, ValueError):
            self._set_blank()
            return
        number = max(number, self._low)
        self._spin.setValue(number if self._is_float else int(number))


class TextOptionWidget(OptionWidget):
    """A free-form string option."""

    def __init__(self, descriptor: OptionDescriptor, parent=None):
        super().__init__(descriptor, parent)
        self._edit = QLineEdit()
        self._edit.setPlaceholderText("--")
        self._install(self._edit)
        self._editor = self._edit

    def value(self) -> str:
        text = self._edit.text().strip()
        if text == "" or text == "--":
            return ""
        return text

    def set_value(self, value: str) -> None:
        if value is None or value == "" or value == "--":
            self._edit.clear()
            return
        self._edit.setText(value)


def create_option_widget(descriptor: OptionDescriptor) -> OptionWidget:
    """Build the editor widget matching one option descriptor."""
    if descriptor.type == OptionType.BOOL:
        return BoolOptionWidget(descriptor)
    constraint = descriptor.constraint
    if constraint and constraint[0] == OptionConstraint.RANGE:
        return RangeOptionWidget(descriptor)
    if constraint and constraint[0] == OptionConstraint.LIST:
        return ListOptionWidget(descriptor)
    return TextOptionWidget(descriptor)
