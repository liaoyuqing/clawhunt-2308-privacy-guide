# 微信隐私接口与页面调用对照表

本表与 `sample/app.json` 的 `pages`、`requiredPrivateInfos`、`permission` 三段配置逐项对齐；`tools/check_privacy.py --mapping` 会读取 app.json 做双向差集校验。表中页面路径均为已注册页面，路径格式为 `pages/<模块>/<页面>/index`。

| 微信接口 | 调用页面路径 | 用途 | 必需性 | 授权时机与替代方案 |
| --- | --- | --- | --- | --- |
| getPhoneNumber | pages/auth/login/index | 会员注册登录与账号绑定，用微信手机号快捷验证替代手工输入 | 必需 | 用户点击「微信一键登录」按钮后触发；未登录也可在登录页触发，回调后走「手机号 → 绑定会员企业」流程；拒绝时改用短信验证码注册 |
| chooseMedia | pages/staff/checkin/index | 员工到访签到拍照留证，支持现场拍摄与选择已有素材 | 必需 | 点击「签到拍照」时弹出相机授权；拒绝后签到记录标记为「无影像」，仍保留扫码时间与位置 |
| chooseImage | pages/space/photo/index | 会员上传空间实拍图与活动素材，用于空间详情展示 | 可选 | 点击「上传图片」时选择相册；拒绝后仅影响图片上传，空间详情浏览不受限 |
| scanCode | pages/staff/checkin/index | 扫描空间前台签到码完成到访登记，替代手工输入签到码 | 必需 | 员工进入签到页点击「扫码签到」时调起；相机权限被拒绝时改用替代方案手工输入 6 位签到码 |
| getLocation | pages/map/resource/index | 资源地图定位当前所在空间，计算就近空间与步行路径 | 可选 | 首次打开资源地图时弹窗申请；拒绝后可手动选点，功能不完全不可用 |
| chooseLocation | pages/map/picker/index | 会员在地图上手动选择到访地点，替代自动定位 | 可选 | 点击「手动选点」时打开地图选点器；不获取实时定位，仅返回用户选中的坐标；拒绝后可用替代方案按空间名称搜索 |
| getUserProfile | pages/member/profile/index | 已废弃接口，替代方案为 chooseAvatar 头像填写能力 + nickname 类型输入框，采集微信昵称与头像 | 可选 | 会员进入「我的名片」点击头像时使用chooseAvatar；拒绝后使用默认头像与手工昵称 |

说明：上表 7 个接口覆盖订单要求的 6 个接口（getPhoneNumber、chooseMedia、chooseImage、scanCode、getLocation、getUserProfile 替代方案），并补充 chooseLocation 以对应 app.json 中 `requiredPrivateInfos` 的第二项。表中不含任何真实 AppID、密钥或后台截图。
