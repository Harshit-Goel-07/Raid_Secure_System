"""Demo script showcasing the storage system functionality."""

import tempfile
import shutil
from pathlib import Path
from storage.config import Config, VaultConfig, NodesConfig, ChunkingConfig, IntegrityConfig, MetadataConfig, HealingConfig, LoggingConfig
from storage.storage_manager import StorageManager
from storage.verifier import Verifier, FileStatus
from storage.healer import Healer
from storage.node_manager import NodeManager
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()


def demo_basic_workflow():
    """Demo: Basic store and retrieve workflow."""
    console.print(Panel.fit(
        "[bold cyan]Demo 1: Basic Store and Retrieve[/bold cyan]",
        border_style="blue"
    ))
    
    temp_dir = tempfile.mkdtemp()
    try:
        config = Config(
            vault=VaultConfig(path=temp_dir, max_capacity_gb=1),
            nodes=NodesConfig(count=5, prefix="node_"),
            chunking=ChunkingConfig(chunk_size_bytes=1024, replication_factor=2),
            integrity=IntegrityConfig(hash_algorithm="sha256"),
            metadata=MetadataConfig(replica_count=1),
            healing=HealingConfig(auto_heal_enabled=False, dry_run=False),
            logging=LoggingConfig(level="INFO", audit_log_path=f"{temp_dir}/audit.log")
        )
        
        node_manager = NodeManager(config)
        node_manager.initialize_vault()
        storage_manager = StorageManager(config)
        
        console.print("\n[blue]1. Creating test file...[/blue]")
        test_file = Path(temp_dir) / "document.txt"
        test_data = b"This is a test document for the storage system."
        test_file.write_bytes(test_data)
        console.print(f"   Created: {test_file.name} ({len(test_data)} bytes)")
        
        console.print("\n[blue]2. Storing file in vault...[/blue]")
        file_id = storage_manager.store_file(str(test_file))
        console.print(f"   File ID: {file_id}")
        
        console.print("\n[blue]3. Listing stored files...[/blue]")
        files = storage_manager.list_files()
        for f in files:
            console.print(f"   - {f['filename']} ({f['size']} bytes)")
        
        console.print("\n[blue]4. Retrieving file from vault...[/blue]")
        retrieved_file = Path(temp_dir) / "retrieved.txt"
        storage_manager.get_file(file_id, str(retrieved_file))
        console.print(f"   Retrieved: {retrieved_file.name}")
        
        console.print("\n[blue]5. Verifying integrity...[/blue]")
        assert retrieved_file.read_bytes() == test_data
        console.print("   ✓ File integrity verified!")
        
        console.print("\n[bold green]✓ Demo 1 Complete![/bold green]\n")
    
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def demo_corruption_and_repair():
    """Demo: Corruption detection and automatic repair."""
    console.print(Panel.fit(
        "[bold cyan]Demo 2: Corruption Detection and Repair[/bold cyan]",
        border_style="blue"
    ))
    
    temp_dir = tempfile.mkdtemp()
    try:
        config = Config(
            vault=VaultConfig(path=temp_dir, max_capacity_gb=1),
            nodes=NodesConfig(count=5, prefix="node_"),
            chunking=ChunkingConfig(chunk_size_bytes=1024, replication_factor=2),
            integrity=IntegrityConfig(hash_algorithm="sha256"),
            metadata=MetadataConfig(replica_count=1),
            healing=HealingConfig(auto_heal_enabled=False, dry_run=False),
            logging=LoggingConfig(level="INFO", audit_log_path=f"{temp_dir}/audit.log")
        )
        
        node_manager = NodeManager(config)
        node_manager.initialize_vault()
        storage_manager = StorageManager(config)
        verifier = Verifier(config)
        healer = Healer(config)
        
        console.print("\n[blue]1. Creating and storing file...[/blue]")
        test_file = Path(temp_dir) / "data.bin"
        test_file.write_bytes(b"X" * 2000)
        file_id = storage_manager.store_file(str(test_file))
        console.print(f"   File ID: {file_id}")
        
        console.print("\n[blue]2. Verifying file health...[/blue]")
        verification = verifier.verify_file(file_id)
        console.print(f"   Status: [green]{verification.status.value}[/green]")
        
        console.print("\n[blue]3. Simulating chunk corruption...[/blue]")
        file_info = storage_manager.get_file_info(file_id)
        chunk_record = file_info["chunks"][0]
        node_id = chunk_record["nodes"][0]
        node_path = node_manager.get_node_path(node_id)
        chunk_file = node_path / f"{chunk_record['chunk_id']}.chunk"
        chunk_file.write_bytes(b"CORRUPTED DATA")
        console.print(f"   Corrupted chunk in {node_id}")
        
        console.print("\n[blue]4. Detecting corruption...[/blue]")
        verification = verifier.verify_file(file_id)
        console.print(f"   Status: [yellow]{verification.status.value}[/yellow]")
        console.print(f"   Corrupted chunks: {verification.corrupted_chunks}")
        
        console.print("\n[blue]5. Repairing file...[/blue]")
        repair = healer.repair_file(file_id)
        console.print(f"   Chunks repaired: {repair.chunks_repaired}")
        
        console.print("\n[blue]6. Verifying repair...[/blue]")
        verification = verifier.verify_file(file_id)
        console.print(f"   Status: [green]{verification.status.value}[/green]")
        
        console.print("\n[bold green]✓ Demo 2 Complete![/bold green]\n")
    
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def demo_vault_health():
    """Demo: Vault health monitoring."""
    console.print(Panel.fit(
        "[bold cyan]Demo 3: Vault Health Monitoring[/bold cyan]",
        border_style="blue"
    ))
    
    temp_dir = tempfile.mkdtemp()
    try:
        config = Config(
            vault=VaultConfig(path=temp_dir, max_capacity_gb=1),
            nodes=NodesConfig(count=5, prefix="node_"),
            chunking=ChunkingConfig(chunk_size_bytes=1024, replication_factor=2),
            integrity=IntegrityConfig(hash_algorithm="sha256"),
            metadata=MetadataConfig(replica_count=1),
            healing=HealingConfig(auto_heal_enabled=False, dry_run=False),
            logging=LoggingConfig(level="INFO", audit_log_path=f"{temp_dir}/audit.log")
        )
        
        node_manager = NodeManager(config)
        node_manager.initialize_vault()
        storage_manager = StorageManager(config)
        verifier = Verifier(config)
        
        console.print("\n[blue]1. Storing multiple files...[/blue]")
        for i in range(3):
            test_file = Path(temp_dir) / f"file_{i}.txt"
            test_file.write_bytes(f"File {i} content".encode() * 50)
            storage_manager.store_file(str(test_file))
        console.print("   Stored 3 files")
        
        console.print("\n[blue]2. Checking vault health...[/blue]")
        health = verifier.get_vault_health()
        
        table = Table(title="Vault Health", show_header=True, header_style="bold magenta")
        table.add_column("Metric", style="cyan")
        table.add_column("Value", style="white")
        
        health_pct = health.get_overall_health_percentage()
        health_color = "green" if health_pct == 100 else "yellow"
        table.add_row("Overall Health", f"[{health_color}]{health_pct:.1f}%[/{health_color}]")
        table.add_row("Total Files", str(health.total_files))
        table.add_row("Healthy Files", f"[green]{health.healthy_files}[/green]")
        table.add_row("Total Chunks", str(health.total_chunks))
        table.add_row("Healthy Chunks", f"[green]{health.healthy_chunks}[/green]")
        table.add_row("Healthy Nodes", f"[green]{health.healthy_nodes}/{health.total_nodes}[/green]")
        
        console.print()
        console.print(table)
        
        console.print("\n[blue]3. Checking node status...[/blue]")
        node_health = verifier.get_node_health()
        
        node_table = Table(title="Node Status", show_header=True, header_style="bold magenta")
        node_table.add_column("Node", style="cyan", width=10)
        node_table.add_column("Status", style="yellow", width=10)
        node_table.add_column("Chunks", style="blue", justify="right", width=8)
        
        for node_id in sorted(node_health.keys())[:5]:
            nh = node_health[node_id]
            status_color = "green" if nh["status"] == "healthy" else "yellow"
            status_str = f"[{status_color}]{nh['status'].upper()}[/{status_color}]"
            node_table.add_row(node_id, status_str, str(nh["chunk_count"]))
        
        console.print()
        console.print(node_table)
        
        console.print("\n[bold green]✓ Demo 3 Complete![/bold green]\n")
    
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def main():
    """Run all demos."""
    console.print(Panel.fit(
        "[bold cyan]Self-Healing Distributed Secure Storage System[/bold cyan]\n"
        "[yellow]Interactive Demo[/yellow]",
        border_style="blue"
    ))
    
    console.print("\n[bold]Running demonstrations...[/bold]\n")
    
    try:
        demo_basic_workflow()
        demo_corruption_and_repair()
        demo_vault_health()
        
        console.print(Panel.fit(
            "[bold green]All Demos Complete![/bold green]\n"
            "The storage system is working correctly.",
            border_style="green"
        ))
    
    except Exception as e:
        console.print(f"\n[red]Error: {e}[/red]")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
