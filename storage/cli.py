"""Command-line interface for the storage system."""

import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from typing import Optional
from pathlib import Path
import sys

from storage.config import load_config, Config
from storage.node_manager import NodeManager
from storage.exceptions import StorageError

app = typer.Typer(
    name="storage",
    help="Self-Healing Distributed Secure Storage System",
    no_args_is_help=True,
)
console = Console()


def get_config(config_path: str = "config.yaml") -> Config:
    """Load configuration with error handling."""
    try:
        return load_config(config_path)
    except FileNotFoundError:
        console.print("[red]Error: config.yaml not found in current directory[/red]")
        console.print("Please run this command from the project root directory.")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]Error loading configuration: {e}[/red]")
        sys.exit(1)


@app.command()
def init(
    vault_path: Optional[str] = typer.Option(
        None,
        "--vault-path",
        "-p",
        help="Custom path for the vault (overrides config)"
    ),
    config_path: str = typer.Option(
        "config.yaml",
        "--config",
        "-c",
        help="Path to configuration file"
    )
) -> None:
    """
    Initialize the storage vault and create storage nodes.
    
    This creates the vault directory structure and all required
    storage node folders.
    """
    console.print(Panel.fit(
        "[bold cyan]Self-Healing Distributed Secure Storage System[/bold cyan]\n"
        "Initializing vault...",
        border_style="blue"
    ))
    
    try:
        config = get_config(config_path)
        
        if vault_path:
            config.vault.path = vault_path
            console.print(f"[yellow]Using custom vault path: {vault_path}[/yellow]\n")
        
        node_manager = NodeManager(config)
        
        if node_manager.is_initialized():
            console.print("[yellow]⚠ Vault already initialized![/yellow]")
            console.print(f"Location: [cyan]{config.vault.path}[/cyan]")
            
            overwrite = typer.confirm("Do you want to reinitialize (existing data will be preserved)?")
            if not overwrite:
                console.print("[blue]Initialization cancelled.[/blue]")
                return
        
        console.print(f"[blue]Creating vault at:[/blue] [cyan]{config.vault.path}[/cyan]")
        node_manager.initialize_vault()
        
        table = Table(title="Vault Initialization Complete", show_header=True, header_style="bold magenta")
        table.add_column("Component", style="cyan", width=20)
        table.add_column("Status", style="green", width=15)
        table.add_column("Details", style="white")
        
        table.add_row("Vault Directory", "✓ Created", config.vault.path)
        table.add_row("Storage Nodes", "✓ Created", f"{config.nodes.count} nodes (node_01 to node_{config.nodes.count:02d})")
        table.add_row("Metadata Store", "✓ Created", str(node_manager.get_metadata_path()))
        table.add_row("Audit Log", "✓ Created", str(node_manager.get_audit_log_path()))
        table.add_row("Snapshots Dir", "✓ Created", str(node_manager.get_snapshots_path()))
        table.add_row("Quarantine Dir", "✓ Created", str(node_manager.get_quarantine_path()))
        
        console.print("\n")
        console.print(table)
        console.print("\n[bold green]✓ Vault initialized successfully![/bold green]")
        console.print(f"\n[blue]Next steps:[/blue]")
        console.print("  • Use [cyan]storage put <file>[/cyan] to store files")
        console.print("  • Use [cyan]storage list-files[/cyan] to view stored files")
        console.print("  • Use [cyan]storage status[/cyan] to check system health")
        
    except StorageError as e:
        console.print(f"[red]Storage error: {e}[/red]")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]Unexpected error: {e}[/red]")
        sys.exit(1)


@app.command()
def put(
    file_path: str = typer.Argument(..., help="Path to the file to store"),
    file_id: Optional[str] = typer.Option(
        None,
        "--id",
        help="Custom file ID (auto-generated if not provided)"
    ),
    config_path: str = typer.Option(
        "config.yaml",
        "--config",
        "-c",
        help="Path to configuration file"
    )
) -> None:
    """
    Store a file in the secure vault.
    
    The file will be chunked, hashed, and distributed across
    multiple storage nodes with replication.
    """
    try:
        from storage.storage_manager import StorageManager
        from rich.progress import Progress
        
        config = get_config(config_path)
        storage_manager = StorageManager(config)
        
        source_path = Path(file_path)
        if not source_path.exists():
            console.print(f"[red]Error: File not found: {file_path}[/red]")
            sys.exit(1)
        
        file_size = source_path.stat().st_size
        
        console.print(Panel.fit(
            f"[bold cyan]Storing File[/bold cyan]\n"
            f"File: [yellow]{source_path.name}[/yellow]\n"
            f"Size: [cyan]{file_size:,} bytes[/cyan]",
            border_style="blue"
        ))
        
        with Progress() as progress:
            task = progress.add_task("[cyan]Storing...", total=100)
            
            stored_file_id = storage_manager.store_file(file_path, file_id)
            progress.update(task, completed=100)
        
        file_info = storage_manager.get_file_info(stored_file_id)
        
        table = Table(title="File Stored Successfully", show_header=True, header_style="bold green")
        table.add_column("Property", style="cyan", width=20)
        table.add_column("Value", style="white")
        
        table.add_row("File ID", stored_file_id)
        table.add_row("Filename", file_info["filename"])
        table.add_row("Size", f"{file_info['size']:,} bytes")
        table.add_row("Chunks", str(file_info["chunk_count"]))
        table.add_row("Replication", f"{config.chunking.replication_factor}x")
        table.add_row("Hash", file_info["hash"][:32] + "...")
        table.add_row("Created", file_info["created_at"])
        
        console.print("\n")
        console.print(table)
        console.print(f"\n[bold green]✓ File stored successfully![/bold green]")
        console.print(f"\n[blue]To retrieve this file later, use:[/blue]")
        console.print(f"  [cyan]storage get {stored_file_id}[/cyan]")
        
    except StorageError as e:
        console.print(f"[red]Storage error: {e}[/red]")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]Unexpected error: {e}[/red]")
        sys.exit(1)


@app.command()
def get(
    file_id: str = typer.Argument(..., help="File ID to retrieve"),
    output: Optional[str] = typer.Option(
        None,
        "--out",
        "-o",
        help="Output path for the retrieved file"
    ),
    config_path: str = typer.Option(
        "config.yaml",
        "--config",
        "-c",
        help="Path to configuration file"
    ),
    verify_hash: bool = typer.Option(
        True,
        "--verify/--no-verify",
        help="Verify file hash after retrieval"
    )
) -> None:
    """
    Retrieve a file from the secure vault.
    
    Chunks are collected from storage nodes, verified,
    and reassembled into the original file.
    """
    try:
        from storage.storage_manager import StorageManager
        from rich.progress import Progress
        
        config = get_config(config_path)
        storage_manager = StorageManager(config)
        
        file_info = storage_manager.get_file_info(file_id)
        
        if output is None:
            output = file_info["filename"]
        
        output_path = Path(output)
        
        if output_path.exists():
            console.print(f"[yellow]⚠ Output file already exists: {output}[/yellow]")
            overwrite = typer.confirm("Do you want to overwrite it?")
            if not overwrite:
                console.print("[blue]Retrieval cancelled.[/blue]")
                return
        
        console.print(Panel.fit(
            f"[bold cyan]Retrieving File[/bold cyan]\n"
            f"File ID: [yellow]{file_id[:8]}...[/yellow]\n"
            f"Filename: [cyan]{file_info['filename']}[/cyan]\n"
            f"Size: [green]{file_info['size']:,} bytes[/green]\n"
            f"Chunks: [blue]{file_info['chunk_count']}[/blue]",
            border_style="blue"
        ))
        
        with Progress() as progress:
            task = progress.add_task("[cyan]Retrieving chunks...", total=file_info['chunk_count'])
            
            storage_manager.get_file(file_id, str(output_path))
            progress.update(task, completed=file_info['chunk_count'])
        
        retrieved_size = output_path.stat().st_size
        
        table = Table(title="File Retrieved Successfully", show_header=True, header_style="bold green")
        table.add_column("Property", style="cyan", width=20)
        table.add_column("Value", style="white")
        
        table.add_row("File ID", file_id[:16] + "...")
        table.add_row("Filename", file_info["filename"])
        table.add_row("Original Size", f"{file_info['size']:,} bytes")
        table.add_row("Retrieved Size", f"{retrieved_size:,} bytes")
        table.add_row("Output Path", str(output_path.absolute()))
        table.add_row("Chunks", str(file_info['chunk_count']))
        table.add_row("Status", f"[green]{file_info['status']}[/green]")
        
        if verify_hash:
            from storage.integrity import IntegrityChecker
            checker = IntegrityChecker(algorithm=config.integrity.hash_algorithm)
            retrieved_hash = checker.hash_file(str(output_path))
            
            if retrieved_hash == file_info["hash"]:
                table.add_row("Hash Verification", "[green]✓ Passed[/green]")
            else:
                table.add_row("Hash Verification", "[red]✗ Failed[/red]")
                console.print("\n")
                console.print(table)
                console.print(f"\n[red]✗ Hash verification failed![/red]")
                console.print(f"Expected: {file_info['hash']}")
                console.print(f"Got:      {retrieved_hash}")
                sys.exit(1)
        
        console.print("\n")
        console.print(table)
        console.print(f"\n[bold green]✓ File retrieved successfully![/bold green]")
        console.print(f"\n[blue]File saved to:[/blue] [cyan]{output_path.absolute()}[/cyan]")
        
    except StorageError as e:
        console.print(f"[red]Storage error: {e}[/red]")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]Unexpected error: {e}[/red]")
        sys.exit(1)


@app.command()
def verify(
    file_id: Optional[str] = typer.Option(
        None,
        "--id",
        help="Verify specific file only (omits for all files)"
    ),
    config_path: str = typer.Option(
        "config.yaml",
        "--config",
        "-c",
        help="Path to configuration file"
    )
) -> None:
    """
    Verify integrity of stored files.
    
    Checks that all chunks exist and their hashes match
    the stored metadata.
    """
    try:
        from storage.verifier import Verifier, FileStatus
        
        config = get_config(config_path)
        verifier = Verifier(config)
        
        if file_id:
            console.print(Panel.fit(
                f"[bold cyan]Verifying File[/bold cyan]\n"
                f"File ID: [yellow]{file_id[:16]}...[/yellow]",
                border_style="blue"
            ))
            
            verification = verifier.verify_file(file_id)
            
            status_color = "green" if verification.status == FileStatus.HEALTHY else "yellow" if verification.status == FileStatus.DEGRADED else "red"
            status_str = f"[{status_color}]{verification.status.value.upper()}[/{status_color}]"
            
            table = Table(title="File Verification Result", show_header=True, header_style="bold magenta")
            table.add_column("Property", style="cyan", width=20)
            table.add_column("Value", style="white")
            
            table.add_row("File ID", file_id[:16] + "...")
            table.add_row("Filename", verification.filename)
            table.add_row("Size", f"{verification.file_size:,} bytes")
            table.add_row("Status", status_str)
            table.add_row("Chunks", str(verification.chunk_count))
            table.add_row("Healthy", f"[green]{verification.healthy_chunks}[/green]")
            table.add_row("Degraded", f"[yellow]{verification.degraded_chunks}[/yellow]")
            table.add_row("Missing", f"[red]{verification.missing_chunks}[/red]")
            table.add_row("Corrupted", f"[red]{verification.corrupted_chunks}[/red]")
            table.add_row("Recovery %", f"{verification.get_recovery_percentage():.1f}%")
            
            console.print("\n")
            console.print(table)
            
            if verification.status == FileStatus.HEALTHY:
                console.print(f"\n[bold green]✓ File is healthy![/bold green]")
            elif verification.status == FileStatus.DEGRADED:
                console.print(f"\n[bold yellow]⚠ File is degraded but recoverable.[/bold yellow]")
                console.print("Run [cyan]storage repair --id <file_id>[/cyan] to fix it.")
            else:
                console.print(f"\n[bold red]✗ File is unrecoverable![/bold red]")
        else:
            console.print(Panel.fit(
                "[bold cyan]Verifying All Files[/bold cyan]\n"
                "Scanning vault for integrity issues...",
                border_style="blue"
            ))
            
            verifications = verifier.verify_all_files()
            
            if not verifications:
                console.print("[yellow]No files in vault.[/yellow]")
                return
            
            table = Table(title="File Verification Results", show_header=True, header_style="bold magenta")
            table.add_column("File ID", style="cyan", width=16)
            table.add_column("Filename", style="white", width=25)
            table.add_column("Status", style="yellow", width=12)
            table.add_column("Chunks", style="blue", justify="right", width=8)
            table.add_column("Health", style="green", justify="right", width=10)
            
            for v in verifications:
                status_color = "green" if v.status == FileStatus.HEALTHY else "yellow" if v.status == FileStatus.DEGRADED else "red"
                status_str = f"[{status_color}]{v.status.value[:3].upper()}[/{status_color}]"
                
                health_pct = v.get_recovery_percentage()
                health_color = "green" if health_pct == 100 else "yellow" if health_pct >= 50 else "red"
                health_str = f"[{health_color}]{health_pct:.0f}%[/{health_color}]"
                
                table.add_row(
                    v.file_id[:8] + "...",
                    v.filename[:25],
                    status_str,
                    str(v.chunk_count),
                    health_str
                )
            
            console.print("\n")
            console.print(table)
            
            healthy_count = sum(1 for v in verifications if v.status == FileStatus.HEALTHY)
            degraded_count = sum(1 for v in verifications if v.status == FileStatus.DEGRADED)
            unrecoverable_count = sum(1 for v in verifications if v.status == FileStatus.UNRECOVERABLE)
            
            console.print(f"\n[blue]Summary:[/blue]")
            console.print(f"  [green]✓ Healthy: {healthy_count}[/green]")
            if degraded_count > 0:
                console.print(f"  [yellow]⚠ Degraded: {degraded_count}[/yellow]")
            if unrecoverable_count > 0:
                console.print(f"  [red]✗ Unrecoverable: {unrecoverable_count}[/red]")
            
            if degraded_count > 0 or unrecoverable_count > 0:
                console.print(f"\n[yellow]Issues detected! Run [cyan]storage repair[/cyan] to fix degraded files.[/yellow]")
        
    except StorageError as e:
        console.print(f"[red]Storage error: {e}[/red]")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]Unexpected error: {e}[/red]")
        sys.exit(1)


@app.command()
def repair(
    file_id: Optional[str] = typer.Option(
        None,
        "--id",
        help="Repair specific file only (omits for all files)"
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Show what would be repaired without making changes"
    ),
    config_path: str = typer.Option(
        "config.yaml",
        "--config",
        "-c",
        help="Path to configuration file"
    )
) -> None:
    """
    Repair missing or corrupted chunks.
    
    Uses backup replicas to restore missing or corrupted data.
    """
    try:
        from storage.healer import Healer
        
        config = get_config(config_path)
        healer = Healer(config)
        
        if dry_run:
            console.print(Panel.fit(
                "[bold yellow]DRY RUN MODE[/bold yellow]\n"
                "No changes will be made",
                border_style="yellow"
            ))
        
        if file_id:
            console.print(Panel.fit(
                f"[bold cyan]Repairing File[/bold cyan]\n"
                f"File ID: [yellow]{file_id[:16]}...[/yellow]",
                border_style="blue"
            ))
            
            file_repair = healer.repair_file(file_id, dry_run=dry_run)
            
            table = Table(title="File Repair Result", show_header=True, header_style="bold magenta")
            table.add_column("Property", style="cyan", width=20)
            table.add_column("Value", style="white")
            
            table.add_row("File ID", file_id[:16] + "...")
            table.add_row("Filename", file_repair.filename)
            table.add_row("Status", file_repair.status.upper())
            table.add_row("Chunks Repaired", str(file_repair.chunks_repaired))
            table.add_row("Chunks Skipped", str(file_repair.chunks_skipped))
            if file_repair.chunks_failed > 0:
                table.add_row("Chunks Failed", f"[red]{file_repair.chunks_failed}[/red]")
            
            console.print("\n")
            console.print(table)
            
            if file_repair.success:
                console.print(f"\n[bold green]✓ File repaired successfully![/bold green]")
            elif file_repair.error:
                console.print(f"\n[bold red]✗ Repair failed: {file_repair.error}[/bold red]")
            else:
                console.print(f"\n[bold yellow]⚠ File partially repaired.[/bold yellow]")
        else:
            console.print(Panel.fit(
                "[bold cyan]Repairing All Files[/bold cyan]\n"
                "Scanning vault for issues and repairing...",
                border_style="blue"
            ))
            
            repair_report = healer.repair_all_files(dry_run=dry_run)
            
            table = Table(title="Repair Report", show_header=True, header_style="bold magenta")
            table.add_column("Metric", style="cyan", width=25)
            table.add_column("Value", style="white", width=20)
            
            table.add_row("Files Repaired", f"[green]{repair_report.files_repaired}[/green]")
            table.add_row("Files Skipped", str(repair_report.files_skipped))
            if repair_report.files_failed > 0:
                table.add_row("Files Failed", f"[red]{repair_report.files_failed}[/red]")
            
            table.add_row("Chunks Repaired", f"[green]{repair_report.total_chunks_repaired}[/green]")
            table.add_row("Chunks Skipped", str(repair_report.total_chunks_skipped))
            if repair_report.total_chunks_failed > 0:
                table.add_row("Chunks Failed", f"[red]{repair_report.total_chunks_failed}[/red]")
            
            console.print("\n")
            console.print(table)
            
            if repair_report.file_repairs:
                detail_table = Table(title="File Details", show_header=True, header_style="bold magenta")
                detail_table.add_column("File ID", style="cyan", width=16)
                detail_table.add_column("Filename", style="white", width=25)
                detail_table.add_column("Status", style="yellow", width=15)
                detail_table.add_column("Repaired", style="green", justify="right", width=10)
                
                for file_repair in repair_report.file_repairs:
                    if file_repair.status != "healthy":
                        status_color = "green" if file_repair.success else "red"
                        status_str = f"[{status_color}]{file_repair.status.upper()}[/{status_color}]"
                        
                        detail_table.add_row(
                            file_repair.file_id[:8] + "...",
                            file_repair.filename[:25],
                            status_str,
                            str(file_repair.chunks_repaired)
                        )
                
                console.print("\n")
                console.print(detail_table)
            
            console.print(f"\n")
            if repair_report.files_failed == 0:
                console.print(f"[bold green]✓ All repairable files have been fixed![/bold green]")
            else:
                console.print(f"[bold yellow]⚠ Some files could not be fully repaired.[/bold yellow]")
            
            if dry_run:
                console.print(f"\n[yellow]This was a dry run. No changes were made.[/yellow]")
                console.print(f"Run [cyan]storage repair[/cyan] without [cyan]--dry-run[/cyan] to apply repairs.")
        
    except StorageError as e:
        console.print(f"[red]Storage error: {e}[/red]")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]Unexpected error: {e}[/red]")
        sys.exit(1)


@app.command()
def list_files(
    config_path: str = typer.Option(
        "config.yaml",
        "--config",
        "-c",
        help="Path to configuration file"
    )
) -> None:
    """
    List all stored files.
    
    Shows file IDs, names, sizes, and status.
    """
    try:
        from storage.storage_manager import StorageManager
        
        config = get_config(config_path)
        storage_manager = StorageManager(config)
        
        files = storage_manager.list_files()
        
        if not files:
            console.print("[yellow]No files stored in vault.[/yellow]")
            return
        
        table = Table(title="Stored Files", show_header=True, header_style="bold magenta")
        table.add_column("File ID", style="cyan", width=36)
        table.add_column("Filename", style="white", width=30)
        table.add_column("Size", style="green", justify="right", width=15)
        table.add_column("Chunks", style="blue", justify="right", width=8)
        table.add_column("Status", style="yellow", width=12)
        table.add_column("Created", style="white", width=20)
        
        for file_info in files:
            size_str = f"{file_info['size']:,} B"
            if file_info['size'] > 1024 * 1024:
                size_str = f"{file_info['size'] / (1024 * 1024):.2f} MB"
            elif file_info['size'] > 1024:
                size_str = f"{file_info['size'] / 1024:.2f} KB"
            
            status_color = "green" if file_info['status'] == "healthy" else "yellow"
            status_str = f"[{status_color}]{file_info['status']}[/{status_color}]"
            
            created = file_info['created_at'].split('T')[0]
            
            table.add_row(
                file_info['file_id'][:8] + "...",
                file_info['filename'][:30],
                size_str,
                str(file_info['chunks']),
                status_str,
                created
            )
        
        console.print("\n")
        console.print(table)
        console.print(f"\n[blue]Total files: {len(files)}[/blue]")
        
    except StorageError as e:
        console.print(f"[red]Storage error: {e}[/red]")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]Unexpected error: {e}[/red]")
        sys.exit(1)


@app.command()
def status(
    config_path: str = typer.Option(
        "config.yaml",
        "--config",
        "-c",
        help="Path to configuration file"
    )
) -> None:
    """
    Show system health status.
    
    Displays which nodes are healthy, which files are degraded,
    and overall storage usage.
    """
    try:
        from storage.verifier import Verifier
        
        config = get_config(config_path)
        verifier = Verifier(config)
        
        console.print(Panel.fit(
            "[bold cyan]Vault Health Status[/bold cyan]",
            border_style="blue"
        ))
        
        vault_health = verifier.get_vault_health()
        node_health = verifier.get_node_health()
        
        health_pct = vault_health.get_overall_health_percentage()
        health_color = "green" if health_pct == 100 else "yellow" if health_pct >= 50 else "red"
        health_str = f"[{health_color}]{health_pct:.1f}%[/{health_color}]"
        
        table = Table(title="Overall Vault Health", show_header=True, header_style="bold magenta")
        table.add_column("Metric", style="cyan", width=25)
        table.add_column("Value", style="white", width=20)
        
        table.add_row("Overall Health", health_str)
        table.add_row("Total Files", str(vault_health.total_files))
        table.add_row("Healthy Files", f"[green]{vault_health.healthy_files}[/green]")
        if vault_health.degraded_files > 0:
            table.add_row("Degraded Files", f"[yellow]{vault_health.degraded_files}[/yellow]")
        if vault_health.unrecoverable_files > 0:
            table.add_row("Unrecoverable Files", f"[red]{vault_health.unrecoverable_files}[/red]")
        
        table.add_row("Total Chunks", str(vault_health.total_chunks))
        table.add_row("Healthy Chunks", f"[green]{vault_health.healthy_chunks}[/green]")
        if vault_health.degraded_chunks > 0:
            table.add_row("Degraded Chunks", f"[yellow]{vault_health.degraded_chunks}[/yellow]")
        if vault_health.missing_chunks > 0:
            table.add_row("Missing Chunks", f"[red]{vault_health.missing_chunks}[/red]")
        if vault_health.corrupted_chunks > 0:
            table.add_row("Corrupted Chunks", f"[red]{vault_health.corrupted_chunks}[/red]")
        
        table.add_row("Healthy Nodes", f"[green]{vault_health.healthy_nodes}/{vault_health.total_nodes}[/green]")
        if vault_health.degraded_nodes > 0:
            table.add_row("Degraded Nodes", f"[yellow]{vault_health.degraded_nodes}[/yellow]")
        
        size_gb = vault_health.total_size_bytes / (1024 ** 3)
        table.add_row("Total Size", f"{size_gb:.2f} GB")
        
        console.print("\n")
        console.print(table)
        
        node_table = Table(title="Node Status", show_header=True, header_style="bold magenta")
        node_table.add_column("Node ID", style="cyan", width=12)
        node_table.add_column("Status", style="yellow", width=12)
        node_table.add_column("Chunks", style="blue", justify="right", width=10)
        node_table.add_column("Healthy", style="green", justify="right", width=10)
        node_table.add_column("Corrupted", style="red", justify="right", width=12)
        
        for node_id in sorted(node_health.keys()):
            health = node_health[node_id]
            
            status_color = "green" if health["status"] == "healthy" else "yellow" if health["status"] == "degraded" else "red"
            status_str = f"[{status_color}]{health['status'].upper()}[/{status_color}]"
            
            node_table.add_row(
                node_id,
                status_str,
                str(health["chunk_count"]),
                f"[green]{health['healthy_chunks']}[/green]",
                f"[red]{health['corrupted_chunks']}[/red]" if health['corrupted_chunks'] > 0 else "0"
            )
        
        console.print("\n")
        console.print(node_table)
        
        if vault_health.is_healthy():
            console.print(f"\n[bold green]✓ Vault is fully healthy![/bold green]")
        elif vault_health.degraded_files > 0:
            console.print(f"\n[bold yellow]⚠ Vault has degraded files.[/bold yellow]")
            console.print("Run [cyan]storage verify[/cyan] for details.")
            console.print("Run [cyan]storage repair[/cyan] to fix issues.")
        else:
            console.print(f"\n[bold red]✗ Vault has unrecoverable files![/bold red]")
        
    except StorageError as e:
        console.print(f"[red]Storage error: {e}[/red]")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]Unexpected error: {e}[/red]")
        sys.exit(1)


@app.command("create-user")
def create_user(
    username: str = typer.Argument(..., help="Username"),
    password: str = typer.Option(..., "--password", "-p", prompt=True, hide_input=True, help="User password (min 8 chars)"),
    role: str = typer.Option("admin", "--role", "-r", help="Role: admin, operator, or viewer"),
    config_path: str = typer.Option("config.yaml", "--config", "-c", help="Path to config file"),
) -> None:
    """Create a local vault user account."""
    import os
    from storage.auth import AuthManager, AuthError

    config = get_config(config_path)
    vault_path = os.environ.get("RAID_VAULT_PATH") or config.vault.path
    am = AuthManager(
        db_path=Path(vault_path) / "metadata" / "users.db",
        token_ttl_minutes=config.security.token_ttl_minutes,
    )
    try:
        am.create_user(username, password, role)
        console.print(f"[bold green]Created user '{username}' with role '{role}'[/bold green]")
    except AuthError as exc:
        console.print(f"[red]Error: {exc}[/red]")
        sys.exit(1)


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", "--host", help="Bind host (default localhost)"),
    port: int = typer.Option(8000, "--port", help="Bind port"),
    config_path: str = typer.Option("config.yaml", "--config", "-c", help="Path to config file"),
) -> None:
    """Start the FastAPI web server and web console."""
    import uvicorn
    from storage.api import create_app

    config = get_config(config_path)
    api_app = create_app(config)
    console.print(f"[bold green]Starting Raid Secure API at http://{host}:{port}[/bold green]")
    uvicorn.run(api_app, host=host, port=port)


@app.command("verify-logs")
def verify_logs(
    config_path: str = typer.Option("config.yaml", "--config", "-c", help="Path to config file"),
) -> None:
    """Verify the cryptographic hash chain of audit.log."""
    from storage.audit_log import AuditLogger

    config = get_config(config_path)
    logger = AuditLogger(Path(config.logging.audit_log_path))
    res = logger.verify_chain()
    if res.valid:
        console.print(f"[bold green]✓ Audit log chain valid ({res.total_entries} entries)[/bold green]")
    else:
        console.print(f"[bold red]✗ Audit log tampered at seq {res.broken_at_seq}: {res.error}[/bold red]")
        sys.exit(1)


@app.command("audit-os")
def audit_os(
    harden: bool = typer.Option(False, "--harden", help="Apply least-privilege OS permissions"),
    config_path: str = typer.Option("config.yaml", "--config", "-c", help="Path to config file"),
) -> None:
    """Audit (and optionally harden) OS-level vault permissions."""
    from storage.os_hardening import audit_vault_permissions, harden_vault_permissions

    config = get_config(config_path)
    vault_path = Path(config.vault.path)
    if harden:
        res = harden_vault_permissions(vault_path)
        console.print(f"[green]Applied hardening to {len(res['applied'])} path(s).[/green]")
    report = audit_vault_permissions(vault_path)
    console.print(f"[bold cyan]OS Hardening Score: {report['score']}% ({report['passed_checks']}/{report['total_checks']})[/bold cyan]")
    for chk in report["checks"]:
        mark = "[green]✓[/green]" if chk["passed"] else "[red]✗[/red]"
        console.print(f"  {mark} {chk['check']}: {chk['detail']}")


@app.command()
def monitor(
    auto_heal: bool = typer.Option(True, "--auto-heal/--no-auto-heal", help="Auto-heal degraded files"),
    config_path: str = typer.Option("config.yaml", "--config", "-c", help="Path to config file"),
) -> None:
    """Run a monitoring scrub cycle (audit log check + integrity scan + auto-heal)."""
    from storage.monitor import VaultMonitor

    config = get_config(config_path)
    mon = VaultMonitor(config)
    result = mon.run_scrub_cycle(auto_heal=auto_heal)
    console.print(f"[cyan]Scrub complete:[/cyan] Health={result['vault_health_percentage']:.1f}%, AuditValid={result['audit_chain_valid']}, Alerts={len(result['alerts'])}")
    for alert in result["alerts"]:
        console.print(f"  [{alert['severity']}] {alert['type']}: {alert['message']}")


@app.command()
def backup(
    dest: str = typer.Option("backups", "--dest", "-d", help="Backup destination directory"),
    config_path: str = typer.Option("config.yaml", "--config", "-c", help="Path to config file"),
) -> None:
    """Create a 3-2-1 manifest-verified encrypted vault backup archive."""
    from storage.monitor import BackupManager

    config = get_config(config_path)
    mgr = BackupManager(config)
    archive = mgr.create_backup(Path(dest))
    console.print(f"[bold green]✓ Backup created: {archive}[/bold green]")


@app.command("restore-backup")
def restore_backup(
    archive: str = typer.Argument(..., help="Path to backup zip archive"),
    dest: str = typer.Argument(..., help="Directory to restore vault into"),
    config_path: str = typer.Option("config.yaml", "--config", "-c", help="Path to config file"),
) -> None:
    """Verify SHA-256 manifest and restore a vault backup archive."""
    from storage.monitor import BackupManager

    config = get_config(config_path)
    mgr = BackupManager(config)
    res = mgr.verify_and_restore(Path(archive), Path(dest))
    console.print(f"[bold green]✓ Restored {res['verified_files']} verified files to {res['restored_to']}[/bold green]")


if __name__ == "__main__":
    app()
