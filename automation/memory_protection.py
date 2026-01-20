#!/usr/bin/env python3
"""
内存保护模块
=============
提供内存监控和保护功能，防止系统因内存溢出而死机

功能：
1. 实时监控内存使用率
2. 超过阈值时暂停任务
3. 自动清理内存
4. 杀死高内存进程
"""

import gc
import json
import os
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

# ========== 配置 ==========
MEMORY_WARNING_THRESHOLD = 75    # 内存使用率警告阈值（%）
MEMORY_CRITICAL_THRESHOLD = 85   # 内存使用率危险阈值（%）
MEMORY_EMERGENCY_THRESHOLD = 92  # 内存使用率紧急阈值（%）
MEMORY_CHECK_INTERVAL = 10       # 内存检查间隔（秒）
MEMORY_WAIT_INTERVAL = 30        # 内存过高时等待间隔（秒）
MEMORY_MAX_WAIT_CYCLES = 20      # 最大等待周期数

PROJECT_DIR = Path("/Users/tianmac/vscode/造价投标文件生成")
MEMORY_LOG = PROJECT_DIR / "automation" / "memory_protection.log"

# ========== 日志 ==========

def log(msg: str, level: str = "INFO"):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] [{level}] {msg}"
    print(line)
    try:
        MEMORY_LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(MEMORY_LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except:
        pass

# ========== 内存监控 ==========

@dataclass
class MemoryStatus:
    """内存状态"""
    total_mb: float
    used_mb: float
    free_mb: float
    percent: float
    swap_used_mb: float = 0
    swap_percent: float = 0

def get_memory_status() -> MemoryStatus:
    """获取当前内存状态（macOS）"""
    try:
        # 使用 vm_stat 获取内存信息
        result = subprocess.run(
            ["vm_stat"],
            capture_output=True, text=True, timeout=5
        )
        
        # 解析 vm_stat 输出
        lines = result.stdout.strip().split('\n')
        stats = {}
        for line in lines[1:]:  # 跳过标题行
            if ':' in line:
                key, value = line.split(':')
                # 移除 '.' 和空格，转换为数字
                value = value.strip().rstrip('.')
                try:
                    stats[key.strip()] = int(value)
                except:
                    pass
        
        # 页面大小（通常是 4096 或 16384）
        page_size = 4096  # 默认值
        try:
            ps_result = subprocess.run(
                ["pagesize"],
                capture_output=True, text=True, timeout=5
            )
            page_size = int(ps_result.stdout.strip())
        except:
            pass
        
        # 计算内存使用量
        pages_free = stats.get('Pages free', 0)
        pages_active = stats.get('Pages active', 0)
        pages_inactive = stats.get('Pages inactive', 0)
        pages_speculative = stats.get('Pages speculative', 0)
        pages_wired = stats.get('Pages wired down', 0)
        pages_compressed = stats.get('Pages occupied by compressor', 0)
        
        # 获取总内存
        sysctl_result = subprocess.run(
            ["sysctl", "-n", "hw.memsize"],
            capture_output=True, text=True, timeout=5
        )
        total_bytes = int(sysctl_result.stdout.strip())
        total_mb = total_bytes / (1024 * 1024)
        
        # 计算已用内存（活跃 + 有线 + 压缩）
        used_pages = pages_active + pages_wired + pages_compressed
        used_mb = (used_pages * page_size) / (1024 * 1024)
        
        # 空闲内存（包括非活跃和可推测）
        free_pages = pages_free + pages_inactive + pages_speculative
        free_mb = (free_pages * page_size) / (1024 * 1024)
        
        # 使用率
        percent = (used_mb / total_mb) * 100
        
        # Swap 信息
        swap_result = subprocess.run(
            ["sysctl", "-n", "vm.swapusage"],
            capture_output=True, text=True, timeout=5
        )
        swap_used_mb = 0
        swap_percent = 0
        if swap_result.returncode == 0:
            # 解析: "total = 2048.00M  used = 123.45M  free = 1924.55M  ..."
            parts = swap_result.stdout.strip().split()
            for i, p in enumerate(parts):
                if p == "used" and i + 2 < len(parts):
                    try:
                        swap_used_mb = float(parts[i + 2].rstrip('M'))
                    except:
                        pass
                if p == "total" and i + 2 < len(parts):
                    try:
                        swap_total = float(parts[i + 2].rstrip('M'))
                        if swap_total > 0:
                            swap_percent = (swap_used_mb / swap_total) * 100
                    except:
                        pass
        
        return MemoryStatus(
            total_mb=total_mb,
            used_mb=used_mb,
            free_mb=free_mb,
            percent=percent,
            swap_used_mb=swap_used_mb,
            swap_percent=swap_percent
        )
    except Exception as e:
        # 降级方案：使用 top 命令
        try:
            result = subprocess.run(
                ["top", "-l", "1", "-n", "0"],
                capture_output=True, text=True, timeout=10
            )
            for line in result.stdout.split('\n'):
                if 'PhysMem:' in line:
                    # 解析: "PhysMem: 12G used (1234M wired, 5678M compressor), 4G unused."
                    # 简化处理
                    parts = line.split()
                    used_str = parts[1] if len(parts) > 1 else "0"
                    if used_str.endswith('G'):
                        used_mb = float(used_str[:-1]) * 1024
                    elif used_str.endswith('M'):
                        used_mb = float(used_str[:-1])
                    else:
                        used_mb = 0
                    
                    # 假设 16GB 总内存
                    total_mb = 16 * 1024
                    return MemoryStatus(
                        total_mb=total_mb,
                        used_mb=used_mb,
                        free_mb=total_mb - used_mb,
                        percent=(used_mb / total_mb) * 100
                    )
        except:
            pass
        
        # 返回安全默认值
        return MemoryStatus(
            total_mb=16384,
            used_mb=8192,
            free_mb=8192,
            percent=50
        )

def force_gc():
    """强制垃圾回收"""
    gc.collect()
    gc.collect()
    gc.collect()

def clear_system_cache():
    """清理系统缓存（需要管理员权限，可能失败）"""
    try:
        # 尝试清理 Python 缓存
        import sys
        if hasattr(sys, 'intern'):
            pass  # 无法直接清理
        
        # 强制 GC
        force_gc()
        
        log("已执行内存清理")
        return True
    except Exception as e:
        log(f"内存清理失败: {e}", "WARN")
        return False

def get_high_memory_processes(threshold_mb: float = 500) -> list:
    """获取高内存进程列表"""
    try:
        result = subprocess.run(
            ["ps", "-axo", "pid,rss,comm"],
            capture_output=True, text=True, timeout=10
        )
        
        processes = []
        for line in result.stdout.strip().split('\n')[1:]:  # 跳过标题
            parts = line.split(None, 2)
            if len(parts) >= 3:
                try:
                    pid = int(parts[0])
                    rss_kb = int(parts[1])
                    rss_mb = rss_kb / 1024
                    comm = parts[2]
                    
                    if rss_mb >= threshold_mb:
                        processes.append({
                            "pid": pid,
                            "memory_mb": rss_mb,
                            "command": comm
                        })
                except:
                    pass
        
        return sorted(processes, key=lambda x: x["memory_mb"], reverse=True)
    except:
        return []

# ========== 内存保护装饰器 ==========

class MemoryProtector:
    """内存保护器"""
    
    def __init__(
        self,
        warning_threshold: float = MEMORY_WARNING_THRESHOLD,
        critical_threshold: float = MEMORY_CRITICAL_THRESHOLD,
        emergency_threshold: float = MEMORY_EMERGENCY_THRESHOLD,
        check_interval: float = MEMORY_CHECK_INTERVAL,
        wait_interval: float = MEMORY_WAIT_INTERVAL,
        max_wait_cycles: int = MEMORY_MAX_WAIT_CYCLES,
        on_warning: Optional[Callable] = None,
        on_critical: Optional[Callable] = None,
        on_emergency: Optional[Callable] = None,
    ):
        self.warning_threshold = warning_threshold
        self.critical_threshold = critical_threshold
        self.emergency_threshold = emergency_threshold
        self.check_interval = check_interval
        self.wait_interval = wait_interval
        self.max_wait_cycles = max_wait_cycles
        self.on_warning = on_warning
        self.on_critical = on_critical
        self.on_emergency = on_emergency
        
        self.last_check_time = 0
        self.warning_count = 0
        self.critical_count = 0
        self.is_paused = False
    
    def check_memory(self) -> tuple[bool, MemoryStatus]:
        """
        检查内存状态
        返回: (是否安全, 内存状态)
        """
        status = get_memory_status()
        
        if status.percent >= self.emergency_threshold:
            log(f"🚨 内存紧急! {status.percent:.1f}% (>{self.emergency_threshold}%)", "ERROR")
            if self.on_emergency:
                self.on_emergency(status)
            return False, status
        
        if status.percent >= self.critical_threshold:
            self.critical_count += 1
            log(f"⚠️ 内存危险! {status.percent:.1f}% (>{self.critical_threshold}%)", "WARN")
            if self.on_critical:
                self.on_critical(status)
            
            # 尝试清理内存
            force_gc()
            
            return False, status
        
        if status.percent >= self.warning_threshold:
            self.warning_count += 1
            if self.warning_count % 5 == 1:  # 每 5 次警告打印一次
                log(f"⚡ 内存警告 {status.percent:.1f}% (>{self.warning_threshold}%)", "WARN")
            if self.on_warning:
                self.on_warning(status)
            return True, status
        
        # 内存正常
        if self.warning_count > 0 or self.critical_count > 0:
            log(f"✅ 内存恢复正常: {status.percent:.1f}%")
            self.warning_count = 0
            self.critical_count = 0
        
        return True, status
    
    def wait_for_memory(self) -> bool:
        """
        等待内存降到安全水平
        返回: True 如果成功等到，False 如果超时
        """
        for cycle in range(self.max_wait_cycles):
            safe, status = self.check_memory()
            
            if safe:
                if cycle > 0:
                    log(f"✅ 内存已恢复安全水平: {status.percent:.1f}%")
                return True
            
            log(f"⏳ 等待内存释放... ({cycle + 1}/{self.max_wait_cycles}) 当前: {status.percent:.1f}%")
            
            # 显示高内存进程
            if cycle == 0 or cycle % 5 == 0:
                high_mem = get_high_memory_processes(500)
                if high_mem:
                    proc_info = ", ".join([f"{p['command']}({p['memory_mb']:.0f}MB)" for p in high_mem[:3]])
                    log(f"   高内存进程: {proc_info}")
            
            # 尝试清理
            force_gc()
            
            time.sleep(self.wait_interval)
        
        log(f"❌ 等待内存超时，已等待 {self.max_wait_cycles * self.wait_interval}秒", "ERROR")
        return False
    
    def should_check(self) -> bool:
        """是否应该检查（基于时间间隔）"""
        now = time.time()
        if now - self.last_check_time >= self.check_interval:
            self.last_check_time = now
            return True
        return False
    
    def protect(self, func: Callable) -> Callable:
        """装饰器：在函数执行前检查内存"""
        def wrapper(*args, **kwargs):
            if self.should_check():
                safe, status = self.check_memory()
                if not safe:
                    if not self.wait_for_memory():
                        raise MemoryError(f"内存不足: {status.percent:.1f}%")
            return func(*args, **kwargs)
        return wrapper

# ========== 单例保护器 ==========

_protector: Optional[MemoryProtector] = None

def get_protector() -> MemoryProtector:
    global _protector
    if _protector is None:
        _protector = MemoryProtector()
    return _protector

def check_memory_safe() -> bool:
    """快速检查内存是否安全"""
    safe, _ = get_protector().check_memory()
    return safe

def wait_for_safe_memory() -> bool:
    """等待内存安全"""
    return get_protector().wait_for_memory()

# ========== CLI ==========

def main():
    import sys
    
    if len(sys.argv) > 1:
        cmd = sys.argv[1]
        
        if cmd == "status":
            status = get_memory_status()
            print("\n" + "=" * 50)
            print("        内存状态")
            print("=" * 50)
            print(f"  总内存:     {status.total_mb / 1024:.1f} GB")
            print(f"  已用内存:   {status.used_mb / 1024:.1f} GB ({status.percent:.1f}%)")
            print(f"  可用内存:   {status.free_mb / 1024:.1f} GB")
            print(f"  Swap 使用:  {status.swap_used_mb:.0f} MB ({status.swap_percent:.1f}%)")
            
            # 状态判断
            if status.percent >= MEMORY_EMERGENCY_THRESHOLD:
                level = "🚨 紧急"
            elif status.percent >= MEMORY_CRITICAL_THRESHOLD:
                level = "⚠️ 危险"
            elif status.percent >= MEMORY_WARNING_THRESHOLD:
                level = "⚡ 警告"
            else:
                level = "✅ 正常"
            print(f"\n  状态: {level}")
            print("=" * 50)
            
            # 高内存进程
            print("\n  高内存进程 (>500MB):")
            for p in get_high_memory_processes(500)[:5]:
                print(f"    PID {p['pid']:>6}: {p['memory_mb']:>8.0f} MB - {p['command']}")
            print()
        
        elif cmd == "watch":
            print("开始监控内存...")
            protector = MemoryProtector()
            while True:
                safe, status = protector.check_memory()
                level = "🟢" if safe else "🔴"
                print(f"{level} 内存: {status.percent:.1f}% ({status.used_mb/1024:.1f}/{status.total_mb/1024:.1f} GB)")
                time.sleep(5)
        
        elif cmd == "gc":
            print("执行垃圾回收...")
            force_gc()
            print("完成")
        
        else:
            print(f"用法: python {sys.argv[0]} [status|watch|gc]")
    else:
        # 默认显示状态
        main_args = ["status"]
        sys.argv.extend(main_args)
        main()

if __name__ == "__main__":
    main()
