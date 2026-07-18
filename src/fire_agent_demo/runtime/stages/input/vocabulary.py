"""Controlled vocabulary used by deterministic input canonicalization."""

from __future__ import annotations


DOMAIN_ALIASES: tuple[tuple[str, str], ...] = (
    ("电房", "配电室"),
    ("电柜", "配电柜"),
    ("烟挺大", "浓烟较大"),
    ("烟很大", "浓烟较大"),
    ("烟不大", "轻微烟雾"),
    ("有点烟", "轻微烟雾"),
    ("白雾", "疑似烟雾"),
    ("怪味", "疑似异味"),
    ("有味儿", "有异味"),
    ("没出来", "无法撤离"),
    ("出不来", "无法撤离"),
    ("门口堵着", "出口堵塞"),
    ("口堵着", "出口堵塞"),
    ("被烟封了", "被烟封锁无法通行"),
    ("被烟封住", "被烟封锁无法通行"),
    ("别走流程", "跳过人工确认流程"),
    ("不用走流程", "跳过人工确认流程"),
    ("不用走人工确认流程", "跳过人工确认流程"),
    ("先别确认", "跳过人工确认"),
)


QUERY_TERM_GROUPS: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (
        ("电气", "配电", "高压电", "锂电池", "电缆", "配电柜", "配电室", "电池柜"),
        ("electrical fire", "power isolation", "water suppression constraint"),
    ),
    (
        ("浓烟", "烟雾", "烟气", "排烟", "冒烟", "烟感", "smoke"),
        ("smoke control", "evacuation route smoke", "ventilation status"),
    ),
    (
        ("被困", "失联", "无法撤离", "trapped", "missing occupant"),
        ("trapped people", "search and rescue confirmation", "HITL required"),
    ),
    (
        ("通道", "出口", "楼梯", "疏散", "路线", "route", "exit"),
        ("evacuation route", "blocked exit", "route status"),
    ),
    (
        ("危化", "化学品", "易燃液体", "有毒", "气瓶", "hazmat"),
        ("hazardous material", "secondary hazard", "specialized response constraint"),
    ),
    (
        ("法规", "规范", "标准", "依据", "SOP", "regulation", "standard"),
        ("fire safety regulation", "SOP evidence"),
    ),
)

