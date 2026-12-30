"""Данные «Сигналов из SAS»: вход контроллера с найденной цепью, питание шкафа, лист и замечания."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from app.domain.tools.kj.dismantling.page import Page
from app.domain.tools.signals.sas_signals.wires import Circle, Wire


@dataclass(frozen=True)
class SignalPage:
    """Лист проекта: надписи и линии (dismantling.page), кружки клемм и наклонные отрезки."""

    page: Page
    circles: Sequence[Circle] = ()
    slants: Sequence[Wire] = ()


class Kind(StrEnum):
    """Что на входе: сигнал, свободный вход или тот же сигнал на второй стойке."""

    SIGNAL = "Сигнал"
    SPARE = "Резерв"
    TWIN = "Дубль"


class Doubt(StrEnum):
    """Почему сигнал нужно проверить. Значение — сообщение инженеру, код проблемы — имя."""

    NO_TEXT = "У входа есть цепь, но нет названия сигнала. Впишите название по схеме."
    NO_FIELD = "Полевая клемма не найдена: цепь сигнала на листе обрывается. Найдите клемму по схеме."
    OTHER_SHEET = "Цепь сигнала уходит на другой лист проекта. Найдите там клемму полевого шкафа."
    BY_LINK = (
        "Клемма найдена на другом листе по ссылке, но подходящих клемм там несколько: взята ближайшая. "
        "Проверьте её по листу из столбца «Продолжение цепи»."
    )
    NO_STRIP = "Не указан или указан не полностью ряд зажимов полевой клеммы. Уточните его по схеме шкафа."
    NO_PIN = "У полевой клеммы не найден номер. Впишите его по схеме."
    DEVICE = "Провод приходит на прибор, а не на клеммник. Проверьте, куда подключать сигнал в новом проекте."
    NO_WIRE = "Не указан номер провода к полевому шкафу. Впишите его по схеме или на объекте."
    NO_CABINET = "Не найден код полевого шкафа. Впишите его по схеме."
    BY_SUPPLY = (
        "Шкаф взят по питанию в конце цепи: W3.1+ — это шкаф +W3. Проверьте его по листу из столбца "
        "«Продолжение цепи»."
    )
    SPARE_WIRED = "Вход подписан «Резерв», но к нему подведена цепь. Проверьте по схеме, свободен ли он."
    INVERTED = (
        "Сигнал снят с размыкающего контакта 12 реле. Без реле вход сработает наоборот: "
        "учтите это в новом проекте."
    )
    SAME_TERMINAL = "Одна и та же полевая клемма указана у нескольких сигналов. Проверьте по схеме."


@dataclass
class Channel:
    """Один вход контроллера и всё, что удалось найти по его проводу."""

    page: Page
    module: str  # «=D00+W2-A404»
    model: str  # «6MD1021-0AA00»
    name: str  # «E3.4», «IN D10»
    pin: str = ""
    twin: str = ""  # второй контроллер на том же проводе
    relay: str = ""
    contact: str = ""
    text: str = ""
    wire: str = ""
    cabinet: str = ""
    description: str = ""
    strip: str = ""
    terminal: str = ""
    passed: list[str] = field(default_factory=list)  # клеммы своего шкафа по пути
    link: str = ""  # куда уходит цепь: «34.3/3601»
    followed: bool = False  # клемма найдена на другом листе, по ссылке link
    kind: Kind = Kind.SIGNAL
    doubts: list[Doubt] = field(default_factory=list)
    stay: str = ""  # почему сигнал не переносится (transfer.Stay); «» — переносится

    @property
    def label(self) -> str:
        """Вход для сообщений: «=D00+W2-A404 E3.4, стр. 112 (=D00+W2/44)»."""
        return f"{self.module} {self.name}, {self.page.label}"


@dataclass(frozen=True)
class Supply:
    """Клемма полевого шкафа, на которую подан «плюс» для опроса контактов."""

    cabinet: str
    description: str
    terminal: str  # «-X9:1»
    potential: str  # «W2.3+»
    page: Page


@dataclass(frozen=True)
class Lost:
    """То, что не вошло в таблицу: сообщение и где это."""

    code: str
    message: str
    value: str
    is_input: bool = False  # потерян вход контроллера, а не надпись


@dataclass
class SheetResult:
    """Итог разбора листа."""

    channels: list[Channel] = field(default_factory=list)
    supplies: list[Supply] = field(default_factory=list)
    lost: list[Lost] = field(default_factory=list)
    labels: int = 0  # подписей входов на листе, вместе со вторым контроллером
    unit: float = 0.0  # высота подписи входа
