/*
 * 一格「复制」按钮（明细里的机器键用）。
 *
 * 为什么不做成链接 / 不默认展开：机器键只在排障时需要，默认视图里它连文字都不出现。
 * 复制按钮本身不依赖 preact 的运行时（是一个普通函数组件），所以判据能在 node 里
 * 直接把它渲染成文本，不必起浏览器。
 */
import type { ComponentChildren } from "preact";

export interface CopyButtonProps {
  /** 要写进剪贴板的原文（不裁剪、不改写）。 */
  text: string;
  /** 复制的是什么（写进 title / aria-label）。 */
  label?: string;
}

async function writeClipboard(text: string): Promise<void> {
  if (text === "") {
    return;
  }
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    // 剪贴板不可用（老浏览器 / 非安全上下文）：不弹错误，原文仍在页面上可手工选中。
  }
}

export function CopyButton(props: CopyButtonProps): ComponentChildren {
  const what = props.label === undefined ? "这一格" : props.label;
  return (
    <button
      class="btn btn-copy"
      type="button"
      data-copy-text={props.text}
      title={`复制${what}`}
      aria-label={`复制${what}`}
      onClick={() => {
        void writeClipboard(props.text);
      }}
    >
      复制
    </button>
  );
}
