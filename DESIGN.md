# Design System

## Theme
Light theme. 物理场景：团队助理在上午 9:30 打开电脑，靠窗座位有自然光，24 寸显示器。花 2-3 分钟检查同步配置和日志。需要界面干净有序，一眼看到状态。

## Color

Strategy: Restrained（暖橙主色调 + 暖纸白背景，避开蓝/靛蓝 SaaS 惯例）

| Token | Hex | Usage |
|-------|-----|-------|
| bg-primary | #faf9f8 | 窗口背景 |
| bg-surface | #ffffff | 标签页面板、输入框、表格 |
| text-primary | #1b1a19 | 主标题、正文 |
| text-secondary | #706b67 | 副文本、标签、占位符 |
| accent | #c2410c | 主按钮、选中标签下划线 |
| accent-hover | #9a3412 | 按钮悬停 |
| accent-bg | #fff7ed | 选中行背景、焦点提示 |
| success | #15803d | 成功状态 |
| error | #b91c1c | 错误状态 |
| warning | #d97706 | 警告/进行中 |
| border | #e7e5e4 | 组件边框、分隔线 |
| border-focus | #c2410c | 输入框聚焦边框 |
| scrollbar | #d6d3d1 | 滚动条 |
| scrollbar-hover | #b8b4b0 | 滚动条悬停 |
| disabled-bg | #f5f5f4 | 禁用态背景 |
| disabled-text | #a8a29e | 禁用态文字 |
| group-header-bg | #faf9f8 | 分组标题背景 |

## Typography

System fonts, no custom web fonts. Monospace on Windows: Consolas.

| Level | Size | Weight | Usage |
|-------|------|--------|-------|
| H1 | 20px | 600 | 标签页标题 |
| H2 | 15px | 600 | 区块标题 |
| Body | 13px | 400 | 正文、表格内容 |
| Caption | 11px | 400 | 辅助信息、时间戳 |
| Mono | 12px | 400 | 日志内容 |

Line-height: body 1.5, heading 1.3, mono 1.4.

## Spacing

Base unit: 4px. Common values: 4 8 12 16 20 24 32.
Tab content padding: 24px. Between sections: 20px. Within section: 12px.

## Components

### Tabs
- Inactive: 13px, 400 weight, #706b67, no bottom border
- Active: same size, 600 weight, #1b1a19, 2px #c2410c bottom border
- Hover (inactive): #1b1a19 text, no border change

### Buttons (Primary)
- Background #c2410c, white text, 6px radius, 6px 16px padding, 500 weight
- Hover: #9a3412, Pressed: #7c2d12
- Disabled: #e7e5e4 bg, #a8a29e text

### Buttons (Secondary)
- Border 1px #e7e5e4, #ffffff bg, #1b1a19 text
- Hover: #faf9f8 bg, Pressed: #f5f5f4 bg

### Input Fields
- Border 1px #e7e5e4, 6px radius, 8px 12px padding
- Focus: border #c2410c
- Placeholder: #a8a29e

### Tables
- Border 1px #e7e5e4, 8px radius
- Header: transparent bg, bottom border #e7e5e4, 600 weight, 11px, uppercase
- Row: alternating transparent / #faf9f8
- Selected row: #fff7ed
- Grid lines: #f5f5f4

### Toggle Switch
- Width 40px, height 22px
- Off: #e7e5e4 bg, round knob
- On: #15803d bg, right-aligned knob
- Custom QWidget painting, no bitmap images

### Scrollbar
- Width 8px, background transparent
- Handle: #d6d3d1, 4px radius
- Handle hover: #b8b4b0
