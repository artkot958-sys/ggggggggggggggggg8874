using Godot;
using System;
using System.Collections.Generic;

// An intentionally compact, single-player prototype. All models are made at runtime.
public partial class Game : Node3D
{
    private CharacterBody3D player = null!;
    private Camera3D camera = null!;
    private Label hud = null!, message = null!, crosshair = null!;
    private Node3D? baseNode;
    private readonly Random random = new(42);
    private readonly List<Creature> creatures = new();
    private readonly Dictionary<string, int> bag = new() { ["wood"] = 0, ["stone"] = 0, ["cloth"] = 0 };
    private int health = 100, food = 100, woodInCupboard, stoneInCupboard, baseHealth = 100, bench;
    private bool axe, pickaxe, spear, stoneBase;
    private double upkeepTimer, hungerTimer, messageTimer, hitCooldown;
    private float pitch;

    public override void _Ready()
    {
        MakeWorld();
        MakePlayer();
        MakeUi();
        Input.MouseMode = Input.MouseModeEnum.Captured;
        Say("Добро пожаловать! Бейте деревья и камни левой кнопкой мыши.", 7);
    }

    private static StandardMaterial3D Material(Color color) => new() { AlbedoColor = color, Roughness = 1f };
    private MeshInstance3D Box(Node3D parent, Vector3 position, Vector3 size, Color color, bool collision = false)
    {
        var node = new MeshInstance3D { Mesh = new BoxMesh { Size = size }, Position = position, MaterialOverride = Material(color) };
        parent.AddChild(node);
        if (collision)
        {
            var body = new StaticBody3D();
            node.AddChild(body);
            body.AddChild(new CollisionShape3D { Shape = new BoxShape3D { Size = size } });
        }
        return node;
    }
    private MeshInstance3D Sphere(Node3D parent, Vector3 position, float radius, Color color)
    {
        var node = new MeshInstance3D { Mesh = new SphereMesh { Radius = radius, Height = radius * 2 }, Position = position, MaterialOverride = Material(color) };
        parent.AddChild(node);
        return node;
    }
    private void MakeWorld()
    {
        var environment = new WorldEnvironment();
        environment.Environment = new Godot.Environment { BackgroundMode = Godot.Environment.BGMode.Color, BackgroundColor = new Color("87b8ce"), AmbientLightSource = Godot.Environment.AmbientSource.Color, AmbientLightColor = Colors.White, AmbientLightEnergy = 0.7f };
        AddChild(environment);
        AddChild(new DirectionalLight3D { RotationDegrees = new Vector3(-55, -30, 0), LightEnergy = 1.1f });
        Box(this, new Vector3(0, -0.6f, 0), new Vector3(100, 1, 100), new Color("66834b"), true);
        Box(this, new Vector3(0, -1.2f, 0), new Vector3(180, 0.2f, 180), new Color("4d91a8"));
        // The central clearing is left empty so the player has space to build.
        for (int i = 0; i < 55; i++)
        {
            Vector3 pos = RandomPosition(10, 44);
            var tree = new ResourceNode("дерево", 5, pos);
            AddChild(tree);
            Box(tree, new Vector3(0, 1.5f, 0), new Vector3(.7f, 3, .7f), new Color("715039"));
            Sphere(tree, new Vector3(0, 3.6f, 0), 1.7f, new Color("365d32"));
            AddCollider(tree, new BoxShape3D { Size = new Vector3(1.1f, 3.4f, 1.1f) }, new Vector3(0, 1.7f, 0));
        }
        for (int i = 0; i < 35; i++)
        {
            Vector3 pos = RandomPosition(7, 45);
            var rock = new ResourceNode("камень", 5, pos);
            AddChild(rock);
            var model = Sphere(rock, new Vector3(0, .55f, 0), .8f, new Color("8c908b"));
            model.Scale = new Vector3(1.2f, .7f, 1);
            AddCollider(rock, new SphereShape3D { Radius = .8f }, new Vector3(0, .55f, 0));
        }
        for (int i = 0; i < 18; i++)
        {
            var hemp = new ResourceNode("ткань", 1, RandomPosition(5, 40));
            AddChild(hemp);
            Box(hemp, new Vector3(0, .35f, 0), new Vector3(.5f, .7f, .5f), new Color("7ca641"));
            AddCollider(hemp, new BoxShape3D { Size = new Vector3(.8f, 1, .8f) }, new Vector3(0, .5f, 0));
        }
        for (int i = 0; i < 5; i++) SpawnCreature(RandomPosition(15, 38));
    }
    private Vector3 RandomPosition(float minDistance, float maxDistance)
    {
        double angle = random.NextDouble() * Math.Tau;
        float distance = minDistance + (float)random.NextDouble() * (maxDistance - minDistance);
        return new Vector3(Mathf.Cos((float)angle) * distance, 0, Mathf.Sin((float)angle) * distance);
    }
    private static void AddCollider(Node3D node, Shape3D shape, Vector3 offset)
    {
        var body = new StaticBody3D();
        node.AddChild(body);
        body.AddChild(new CollisionShape3D { Shape = shape, Position = offset });
    }
    private void MakePlayer()
    {
        player = new CharacterBody3D { Position = new Vector3(0, 1.1f, 0) };
        AddChild(player);
        player.AddChild(new CollisionShape3D { Shape = new CapsuleShape3D { Radius = .35f, Height = 1.8f } });
        camera = new Camera3D { Position = new Vector3(0, .65f, 0), Current = true };
        player.AddChild(camera);
    }
    private void MakeUi()
    {
        var canvas = new CanvasLayer(); AddChild(canvas);
        hud = new Label { Position = new Vector2(18, 15) };
        hud.AddThemeFontSizeOverride("font_size", 18); canvas.AddChild(hud);
        message = new Label { Position = new Vector2(18, 275) };
        message.AddThemeFontSizeOverride("font_size", 20); canvas.AddChild(message);
        crosshair = new Label { Text = "+", HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, MouseFilter = Control.MouseFilterEnum.Ignore };
        crosshair.SetAnchorsAndOffsetsPreset(Control.LayoutPreset.Center);
        crosshair.Position = new Vector2(-10, -20);
        crosshair.AddThemeFontSizeOverride("font_size", 28); canvas.AddChild(crosshair);
        var controls = new Label { Text = "WASD — движение  |  пробел — прыжок  |  ЛКМ — добыча / атака  |  Esc — курсор\n1 — топор   2 — кирка   3 — копьё   4 — верстак   5 — база   6 — улучшить базу\n7 — положить ресурсы в шкаф   8 — поесть (ткань)   R — вернуться к базе" };
        controls.SetAnchorsAndOffsetsPreset(Control.LayoutPreset.BottomLeft);
        controls.Position = new Vector2(18, -95);
        controls.AddThemeFontSizeOverride("font_size", 16); canvas.AddChild(controls);
        RefreshHud();
    }
    public override void _UnhandledInput(InputEvent e)
    {
        if (e is InputEventMouseMotion motion && Input.MouseMode == Input.MouseModeEnum.Captured)
        {
            player.RotateY(-motion.Relative.X * .0025f);
            pitch = Mathf.Clamp(pitch - motion.Relative.Y * .0025f, -1.45f, 1.45f);
            camera.Rotation = new Vector3(pitch, 0, 0);
        }
        if (e is InputEventMouseButton mouse && mouse.Pressed && mouse.ButtonIndex == MouseButton.Left)
        {
            if (Input.MouseMode != Input.MouseModeEnum.Captured) Input.MouseMode = Input.MouseModeEnum.Captured;
            else Hit();
        }
        if (e is not InputEventKey key || !key.Pressed || key.Echo) return;
        switch (key.Keycode)
        {
            case Key.Escape: Input.MouseMode = Input.MouseMode == Input.MouseModeEnum.Captured ? Input.MouseModeEnum.Visible : Input.MouseModeEnum.Captured; break;
            case Key.Key1: Craft("топор", 40, 25); break;
            case Key.Key2: Craft("кирка", 35, 35); break;
            case Key.Key3: Craft("копьё", 60, 0); break;
            case Key.Key4: CraftBench(); break;
            case Key.Key5: BuildBase(); break;
            case Key.Key6: UpgradeBase(); break;
            case Key.Key7: Store(); break;
            case Key.Key8: Eat(); break;
            case Key.R: if (baseNode != null) { player.GlobalPosition = baseNode.GlobalPosition + new Vector3(0, 1.1f, 5); Say("Вы вернулись к базе."); } break;
        }
        RefreshHud();
    }
    public override void _PhysicsProcess(double delta)
    {
        var input = Vector2.Zero;
        if (Input.MouseMode == Input.MouseModeEnum.Captured)
        {
            if (Input.IsPhysicalKeyPressed(Key.W)) input.Y -= 1;
            if (Input.IsPhysicalKeyPressed(Key.S)) input.Y += 1;
            if (Input.IsPhysicalKeyPressed(Key.A)) input.X -= 1;
            if (Input.IsPhysicalKeyPressed(Key.D)) input.X += 1;
        }
        input = input.Normalized();
        Vector3 direction = player.Transform.Basis * new Vector3(input.X, 0, input.Y);
        Vector3 velocity = player.Velocity;
        velocity.X = direction.X * 5; velocity.Z = direction.Z * 5;
        velocity.Y -= 20 * (float)delta;
        if (Input.IsPhysicalKeyPressed(Key.Space) && player.IsOnFloor() && Input.MouseMode == Input.MouseModeEnum.Captured) velocity.Y = 7;
        player.Velocity = velocity; player.MoveAndSlide();
        if (player.GlobalPosition.Y < -10 || Mathf.Abs(player.GlobalPosition.X) > 49 || Mathf.Abs(player.GlobalPosition.Z) > 49)
            player.GlobalPosition = new Vector3(0, 2, 0);
        UpdateCreatures((float)delta);
        hitCooldown = Math.Max(0, hitCooldown - delta);
        if (messageTimer > 0) { messageTimer -= delta; if (messageTimer <= 0) message.Text = ""; }
        hungerTimer += delta;
        if (hungerTimer >= 15) { hungerTimer -= 15; food = Math.Max(0, food - 5); if (food == 0) Damage(5); RefreshHud(); }
        if (baseNode != null)
        {
            upkeepTimer += delta;
            if (upkeepTimer >= 30)
            {
                upkeepTimer -= 30;
                if (stoneBase && stoneInCupboard >= 10) stoneInCupboard -= 10;
                else if (!stoneBase && woodInCupboard >= 10) woodInCupboard -= 10;
                else { baseHealth -= 20; Say("База гниёт: в шкафу нет нужного материала!"); }
                if (baseHealth <= 0) DestroyBase();
                RefreshHud();
            }
        }
    }
    private void Hit()
    {
        if (hitCooldown > 0) return;
        hitCooldown = .45;
        Vector3 start = camera.GlobalPosition;
        var query = PhysicsRayQueryParameters3D.Create(start, start - camera.GlobalBasis.Z * 4);
        query.Exclude = new Godot.Collections.Array<Rid> { player.GetRid() };
        var result = GetWorld3D().DirectSpaceState.IntersectRay(query);
        if (result.Count == 0) return;
        var collider = result["collider"].AsGodotObject() as Node;
        Node? target = collider?.GetParent();
        if (target is ResourceNode resource)
        {
            int amount = resource.Kind switch { "дерево" => axe ? 20 : 10, "камень" => pickaxe ? 20 : 10, _ => 15 };
            string item = resource.Kind switch { "дерево" => "wood", "камень" => "stone", _ => "cloth" };
            bag[item] += amount; resource.Hits--;
            Say($"Добыто: {resource.Kind} +{amount}");
            if (resource.Hits <= 0) resource.QueueFree();
        }
        else if (target is Creature creature)
        {
            creature.Hp -= spear ? 35 : 15;
            Say($"Попадание! Здоровье зверя: {Math.Max(0, creature.Hp)}");
            if (creature.Hp <= 0) { creatures.Remove(creature); creature.QueueFree(); food = Math.Min(100, food + 25); Say("Зверь побеждён: сытость +25."); }
        }
        RefreshHud();
    }
    private bool Pay(int wood, int stone)
    {
        if (bag["wood"] < wood || bag["stone"] < stone) { Say($"Недостаточно ресурсов: нужно дерева {wood}, камня {stone}."); return false; }
        bag["wood"] -= wood; bag["stone"] -= stone; return true;
    }
    private void Craft(string name, int wood, int stone)
    {
        if (name == "топор" && axe || name == "кирка" && pickaxe || name == "копьё" && spear) { Say("Уже создано."); return; }
        if (!Pay(wood, stone)) return;
        if (name == "топор") axe = true; else if (name == "кирка") pickaxe = true; else spear = true;
        Say($"Создано: {name}. Используется автоматически.");
    }
    private bool NearBase() => baseNode != null && player.GlobalPosition.DistanceTo(baseNode.GlobalPosition) < 8;
    private void CraftBench()
    {
        if (!NearBase()) { Say("Сначала постройте базу и подойдите к ней."); return; }
        if (bench >= 3) { Say("Верстак уже максимального уровня."); return; }
        int wood = 50 * (bench + 1), stone = 30 * (bench + 1);
        if (Pay(wood, stone)) { bench++; Say($"Верстак улучшен до уровня {bench}."); }
    }
    private void BuildBase()
    {
        if (baseNode != null) { Say("База уже построена."); return; }
        if (!Pay(120, 80)) return;
        Vector3 pos = player.GlobalPosition - player.GlobalBasis.Z * 5;
        pos.Y = 0;
        baseNode = new Node3D { Position = pos }; AddChild(baseNode);
        DrawBase();
        baseHealth = 100; upkeepTimer = 0;
        Say("База построена! Подойдите и нажмите 7, чтобы заполнить шкаф.");
    }
    private void DrawBase()
    {
        if (baseNode == null) return;
        foreach (Node child in baseNode.GetChildren()) child.QueueFree();
        Color color = stoneBase ? new Color("929590") : new Color("956c45");
        Box(baseNode, new Vector3(0, .1f, 0), new Vector3(5, .3f, 5), color, true);
        Box(baseNode, new Vector3(-2.4f, 1.6f, 0), new Vector3(.2f, 3, 5), color, true);
        Box(baseNode, new Vector3(2.4f, 1.6f, 0), new Vector3(.2f, 3, 5), color, true);
        Box(baseNode, new Vector3(0, 1.6f, -2.4f), new Vector3(5, 3, .2f), color, true);
        Box(baseNode, new Vector3(-1.65f, 1.6f, 2.4f), new Vector3(1.7f, 3, .2f), color, true);
        Box(baseNode, new Vector3(1.65f, 1.6f, 2.4f), new Vector3(1.7f, 3, .2f), color, true);
        Box(baseNode, new Vector3(0, 3.15f, 0), new Vector3(5, .25f, 5), color, true);
        Box(baseNode, new Vector3(-1.7f, .7f, -1.7f), new Vector3(.8f, 1.4f, .8f), new Color("5b4433"));
    }
    private void UpgradeBase()
    {
        if (!NearBase()) { Say("Подойдите к базе."); return; }
        if (stoneBase) { Say("База уже каменная."); return; }
        if (bench < 1) { Say("Для улучшения нужен верстак 1 уровня (клавиша 4)."); return; }
        if (!Pay(0, 150)) return;
        stoneBase = true; baseHealth = 100; DrawBase(); Say("База улучшена до каменной. Теперь в шкаф нужен камень.");
    }
    private void Store()
    {
        if (!NearBase()) { Say("Подойдите к базе."); return; }
        woodInCupboard += bag["wood"]; stoneInCupboard += bag["stone"];
        bag["wood"] = bag["stone"] = 0; Say("Дерево и камень помещены в шкаф.");
    }
    private void Eat()
    {
        if (bag["cloth"] < 10) { Say("Для еды нужно 10 ткани (временная механика прототипа)."); return; }
        bag["cloth"] -= 10; food = Math.Min(100, food + 25); Say("Сытость восстановлена на 25.");
    }
    private void DestroyBase()
    {
        baseNode?.QueueFree(); baseNode = null; bench = 0; stoneBase = false; woodInCupboard = stoneInCupboard = 0;
        Say("База разрушилась от гниения вместе с верстаком и ресурсами шкафа!", 6);
    }
    private void SpawnCreature(Vector3 position)
    {
        var creature = new Creature { Position = position }; AddChild(creature); creatures.Add(creature);
        Box(creature, new Vector3(0, .55f, 0), new Vector3(1.3f, .8f, 1.8f), new Color("67493b"));
        Box(creature, new Vector3(0, .65f, -.9f), new Vector3(.8f, .7f, .6f), new Color("795543"));
        AddCollider(creature, new BoxShape3D { Size = new Vector3(1.4f, 1.2f, 2.1f) }, new Vector3(0, .6f, 0));
    }
    private void UpdateCreatures(float delta)
    {
        foreach (var c in creatures)
        {
            c.AttackTimer = Math.Max(0, c.AttackTimer - delta);
            Vector3 diff = player.GlobalPosition - c.GlobalPosition; diff.Y = 0;
            float distance = diff.Length();
            if (distance < 12 && distance > 1.6f) c.GlobalPosition += diff.Normalized() * 2.2f * delta;
            if (distance < 1.8f && c.AttackTimer <= 0) { c.AttackTimer = 1.5; Damage(10); }
        }
    }
    private void Damage(int amount)
    {
        health -= amount;
        if (health <= 0)
        {
            health = 100; food = 70; bag["wood"] = bag["stone"] = bag["cloth"] = 0;
            player.GlobalPosition = baseNode != null ? baseNode.GlobalPosition + new Vector3(0, 2, 5) : new Vector3(0, 2, 0);
            Say("Вы погибли и возродились. Ресурсы потеряны.", 5);
        }
        else Say($"Вы получили урон: -{amount} здоровья.");
        RefreshHud();
    }
    private void Say(string text, double seconds = 3) { message.Text = text; messageTimer = seconds; }
    private void RefreshHud()
    {
        hud.Text = $"ДИКИЙ ОСТРОВ — черновик\nЗдоровье: {health}   Сытость: {food}\nДерево: {bag["wood"]}   Камень: {bag["stone"]}   Ткань: {bag["cloth"]}\nИнструменты: {(axe ? "топор " : "")}{(pickaxe ? "кирка " : "")}{(spear ? "копьё" : "камень")}\nВерстак: {bench}   База: {(baseNode == null ? "нет" : $"{baseHealth}% ({(stoneBase ? "камень" : "дерево")})")}\nШкаф: дерево {woodInCupboard}, камень {stoneInCupboard}\nКаждые 30 сек. база требует 10 ед. своего материала.";
    }
}

public partial class ResourceNode : Node3D
{
    public string Kind = ""; public int Hits;
    public ResourceNode() { }
    public ResourceNode(string kind, int hits, Vector3 position) { Kind = kind; Hits = hits; Position = position; }
}
public partial class Creature : Node3D
{
    public int Hp = 70;
    public double AttackTimer;
}
