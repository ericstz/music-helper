"""Which device the models run on."""

from dataclasses import dataclass

import torch


@dataclass(frozen=True)
class DeviceInfo:
    torch_version: str
    cuda: bool
    gpu: str | None

    @property
    def device(self) -> str:
        return "cuda" if self.cuda else "cpu"


def device_info() -> DeviceInfo:
    cuda = torch.cuda.is_available()
    return DeviceInfo(
        torch_version=torch.__version__,
        cuda=cuda,
        gpu=torch.cuda.get_device_name(0) if cuda else None,
    )
